"""Adversarial turn cases and a separate brute-force oracle for small hands."""

from itertools import permutations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import ValidationError

from funatlas.studio.turns import Card, Turn, trace

EXAMPLE = dict(
    energy=2,
    capacity=3,
    hand=[
        dict(id="scout", cost=1),
        dict(id="charge", cost=1, gain=2, grants=["ready"]),
        dict(id="signal", cost=3, requires=["ready"]),
    ],
    goal=["signal"],
)


def test_lost_opportunity_before_illegal_action():
    r = trace(Turn(**EXAMPLE, observed=["scout", "charge", "signal"]))
    assert r.observation == "invalid"
    assert r.first_invalid.step == 3 and r.first_invalid.shortfall == 1
    assert r.first_lost_opportunity == 1 and r.legal_without_path == ["scout"]
    assert r.viable_first == ["charge"] and r.blocked_first[0].reason == "missing_marker"
    assert [s.card for s in r.shortest_example] == ["charge", "signal"]
    assert [s.after for s in r.shortest_example] == [3, 0]
    assert trace(Turn(**EXAMPLE, observed=["charge"])).observation == "open"
    assert trace(Turn(**EXAMPLE, observed=["scout"])).observation == "closed"
    assert trace(Turn(**EXAMPLE, observed=["charge", "signal"])).observation == "achieved"
    assert (
        trace(Turn(**EXAMPLE, observed=["charge", "charge"])).first_invalid.reason
        == "already_played"
    )


def test_cannot_use_gain_to_pay_cost():
    spec = Turn(energy=0, capacity=2, hand=[Card(id="a", cost=1, gain=2)], goal=["a"])
    assert trace(spec).extra_starting_energy == 1
    assert not trace(spec).possible
    assert trace(spec).first_lost_opportunity is None


def test_frozen_markers_mutual_exclusion_and_overflow():
    turn = Turn(
        energy=1,
        capacity=2,
        hand=[
            Card(id="lock", cost=0, gain=8, grants=["used"]),
            Card(id="go", cost=1, forbids=["used"]),
        ],
        goal=["lock", "go"],
        observed=["lock", "go"],
    )
    result = trace(turn)
    assert result.observed_steps[0].overflow == 7
    assert result.first_invalid.reason == "forbidden_marker"
    assert result.viable_first == ["go"]
    assert trace(turn.model_copy(update={"markers": ["used"]})).extra_starting_energy is None


@pytest.mark.parametrize(
    "change",
    [
        {"hand": [dict(id="copy", cost=1)] * 2, "goal": ["copy"]},
        {"energy": 4},
        {"goal": []},
        {"goal": ["signal", "signal"]},
        {"observed": ["unknown"]},
        {"hand": [dict(id="signal", cost=1, requires=["hot"], forbids=["hot"])]},
        {"hand": [dict(id=f"x{i}", cost=0) for i in range(11)], "goal": ["x1"]},
    ],
)
def test_invalid_hands(change):
    with pytest.raises(ValidationError):
        Turn.model_validate(EXAMPLE | change)


@st.composite
def random_turn(draw):
    cap = draw(st.integers(0, 5))
    names = [f"i{i}" for i in range(draw(st.integers(1, 5)))]
    pieces = []
    for name in names:
        a, b = draw(st.integers(0, 5)), draw(st.integers(0, 5))
        pieces.append(
            Card(
                id=name,
                cost=a,
                gain=b,
                requires=["hot"] if draw(st.booleans()) else [],
                forbids=["cold"] if draw(st.booleans()) else [],
                grants=draw(st.sampled_from([[], ["cold"], ["hot"], ["cold", "hot"]])),
            )
        )
    return Turn(
        energy=draw(st.integers(0, cap)),
        capacity=cap,
        hand=pieces,
        goal=draw(st.lists(st.sampled_from(names), unique=True, min_size=1, max_size=len(names))),
        markers=draw(st.sampled_from([[], ["cold"], ["hot"]])),
    )


def paths(spec, start):
    for length in range(1, len(spec.hand) + 1):
        for play in permutations(spec.hand, length):
            energy = start
            active = set(spec.markers)
            for card in play:
                if (
                    energy < card.cost
                    or any(k not in active for k in card.requires)
                    or any(k in active for k in card.forbids)
                ):
                    break
                energy = min(spec.capacity, energy - card.cost + card.gain)
                active.update(card.grants)
            else:
                if set(spec.goal) <= {card.id for card in play}:
                    yield tuple(c.id for c in play)


@given(random_turn())
@settings(max_examples=180, deadline=None)
def test_turn_dp_matches_brute_force(spec):
    result = trace(spec)
    options = list(paths(spec, spec.energy))
    assert result.possible == bool(options)
    assert {x[0] for x in options} == set(result.viable_first)
    assert tuple(s.card for s in result.shortest_example) == (options[0] if options else ())
    minimum = next(
        (
            v - spec.energy
            for v in range(spec.energy, spec.capacity + 1)
            if next(paths(spec, v), None)
        ),
        None,
    )
    assert result.extra_starting_energy == minimum
    assert len(result.viable_first) + len(result.legal_without_path) + len(
        result.blocked_first
    ) == len(spec.hand)
