"""Cross-check closed forms against explicit enumeration of physical subsets and assignments."""

from itertools import combinations, permutations, product
from math import comb

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import ValidationError

from funatlas.studio.draws import Draw, Fixed, compare, odds
from funatlas.studio.offers import Shop, refresh
from funatlas.studio.outcomes import Observation, bounds


@st.composite
def hands(draw):
    n = draw(st.integers(1, 10))
    size = draw(st.integers(0, n))
    deck = draw(st.lists(st.sampled_from("abxo"), min_size=n, max_size=n))
    fixed = deck[: draw(st.integers(0, size))]

    def parts(cards):
        return dict(zip(("a", "b", "flex", "other"), [cards.count(x) for x in "abxo"], strict=True))

    goal = "pair" if "b" in deck else draw(st.sampled_from(["one", "pair"]))
    counts = parts(deck)
    del counts["other"]
    return (
        deck,
        fixed,
        Draw(
            deck=n,
            hand=size,
            goal=goal,
            **counts,
            fixed=Fixed(**parts(fixed)),
            cost_a=draw(st.integers(0, 5)),
            cost_b=draw(st.integers(0, 5)),
            cost_flex=draw(st.integers(0, 5)),
            energy=draw(st.integers(0, 10)),
        ),
    )


@given(hands())
@settings(max_examples=240, deadline=None)
def test_draw_exhaustive_small_decks(sample):
    deck, fixed, spec = sample
    result = odds(spec)
    available = payable = total = 0
    costs = {"a": spec.cost_a, "b": spec.cost_b, "x": spec.cost_flex}
    blocked = []
    for rest in combinations(deck[len(fixed) :], spec.hand - len(fixed)):
        hand = tuple(fixed) + rest
        total += 1
        if spec.goal == "pair":
            assignments = [
                costs[a] + costs[b] for a, b in permutations(hand, 2) if a in "ax" and b in "bx"
            ]
        else:
            assignments = [costs[a] for a in hand if a in "ax"]
        if assignments:
            available += 1
            if min(assignments) <= spec.energy:
                payable += 1
            else:
                blocked.append(min(assignments))
    assert int(result.equally_likely_hands) == total
    assert int(result.available_hands) == available
    assert int(result.payable_hands) == payable
    assert result.missing + result.blocked_by_cost + result.playable == pytest.approx(1)
    assert result.example_required_energy == min(blocked, default=None)
    assert bool(result.example_blocked) == bool(blocked)


def test_cost_counterexample():
    spec = dict(deck=12, a=2, b=2, cost_a=2, energy=2)
    a, b = Draw(**spec, hand=4), Draw(**spec, hand=5)
    result = compare(a, b)
    assert result.before.available == pytest.approx(29 / 99)
    assert result.after.available == pytest.approx(43 / 99)
    assert result.playable_delta_pp == 0
    assert result.changed_fields == ["hand"]
    assert result.before.example_required_energy == 3
    assert compare(b, a).availability_delta_pp == -result.availability_delta_pp
    funded = Draw(**(spec | {"energy": 3}), hand=4)
    assert compare(a, funded).playable_delta_pp > 0
    assert compare(funded, a).playable_delta_pp < 0
    assert compare(a, a).changed_fields == []


def test_flex_is_one_physical_copy():
    assert odds(Draw(deck=2, hand=2, a=0, flex=1, energy=5)).available == 0
    assert odds(Draw(deck=2, hand=2, a=0, flex=2, energy=2)).playable == 1
    guaranteed = Draw(deck=500, hand=25, a=1, b=1, energy=2, fixed=Fixed(a=1, b=1))
    r = odds(guaranteed)
    assert r.payable_hands == str(comb(498, 23))
    assert r.playable == 1


@pytest.mark.parametrize(
    "invalid",
    [
        {"sampling": "ordered"},
        {"deck": 0},
        {"hand": 4},
        {"a": True},
        {"fixed": {"b": 2}},
        {"a": 2, "b": 2},
        {"goal": "one"},
        {"cost_a": -1},
        {"energy": 1.5},
        {"fixed": {"a": 1, "b": 1, "other": 1}},
        {"unknown": True},
    ],
)
def test_invalid_draws(invalid):
    with pytest.raises(ValidationError):
        Draw.model_validate(dict(deck=3, hand=2, a=1, b=1, energy=1) | invalid)


def test_cannot_compare_different_objectives():
    with pytest.raises(ValueError):
        compare(
            Draw(deck=5, hand=2, a=2, goal="one", energy=1),
            Draw(deck=5, hand=2, a=2, b=2, energy=1),
        )


def test_shop_subsets():
    for n in range(1, 9):
        for slots in range(1, n + 1):
            absent = set(range(slots, n))
            for lock in range(slots):
                first = set(range(slots))
                displays = [
                    set(range(lock)) | set(subset)
                    for subset in combinations(range(lock, n), slots - lock)
                ]
                for new, targets in product(
                    range(min(n - slots, slots - lock) + 1), range(n - slots + 1)
                ):
                    sets = [s for s in displays if len(s - first) >= new]
                    desired = set(range(slots, slots + targets))
                    hits = sum(bool(s & desired) for s in sets)
                    spec = Shop(
                        pool=n, slots=slots, locked=lock, minimum_new=new, targets=targets, cash=0
                    )
                    r = refresh(spec)
                    assert r.allowed_displays == str(len(sets))
                    assert r.target_displays == str(hits)
                    assert r.probability_can_buy_target == hits / len(sets)
                    assert r.probability_new_if_refreshed == sum(
                        bool(s & absent) for s in sets
                    ) / len(sets)
                    assert sum(int(row.displays) for row in r.possible_novelty) == len(sets)


@pytest.mark.parametrize(
    "cash,legal,obtainable", [(1, False, 0), (2, True, 0), (5, True, 0), (6, True, 1)]
)
def test_refresh_does_not_entail_purchase(cash, legal, obtainable):
    result = refresh(Shop(pool=4, slots=3, locked=1, minimum_new=1, cash=cash, fee=2, buy_price=4))
    assert result.guaranteed_target_if_refreshed
    assert result.legal_refresh == legal
    assert result.probability_can_buy_target == obtainable


@pytest.mark.parametrize(
    "kwargs",
    [
        {"minimum_new": 2},
        {"slots": 5},
        {"locked": 3},
        {"targets": 2},
        {"slots": 0},
        {"cash": False},
    ],
)
def test_invalid_shops(kwargs):
    with pytest.raises(ValidationError):
        Shop.model_validate(dict(pool=4, slots=3, cash=2) | kwargs)


def test_observational_equivalence():
    obs = Observation(exposed=50, success_exposed=30, unexposed=50, success_unexposed=20)
    result = bounds(obs)
    assert result.group_difference_pp == 20
    assert result.minimum.effect_pp == -40
    assert result.maximum.effect_pp == 60
    for missing_yes, missing_no in product(range(51), repeat=2):
        effect = 30 + missing_yes - 20 - missing_no
        assert result.minimum.effect_pp <= effect <= result.maximum.effect_pp


def test_bound_counts():
    with pytest.raises(ValidationError):
        Observation(exposed=1, success_exposed=2, unexposed=2, success_unexposed=1)
