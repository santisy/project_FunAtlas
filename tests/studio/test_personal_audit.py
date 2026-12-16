"""Synthetic controls for the first-person audit. No provider, index or source archive."""

import copy

import pytest

from research.data_recovery import personal_audit as audit
from research.data_recovery.reading import Item

FULL = (1, 1, 1, 1, 1)
SPLIT = (1, 1, 0, 1, 0)


def test_large_draw_contains_every_approval_and_at_most_one_control_per_four():
    rows = {
        str(i): dict(verdict="supported" if i < 713 else "check-precision") for i in range(1100)
    }
    panels = audit.deal("depth", rows)
    assert panels == audit.deal("depth", dict(reversed(rows.items())))
    assert max(map(len, panels.values())) <= 220
    ids = [u for group in panels.values() for u in group]
    assert len(set(ids)) == len(ids) == 713 + 713 // 4
    assert set(map(str, range(713))) <= set(ids)
    assert audit.deal("coverage", {}) == {}


def test_a_unanimous_control_cannot_reenter_after_a_negative_model_check():
    rows = {
        key: dict(stratum="person", verdict=label)
        for key, label in (("1", "supported"), ("2", "supported"), ("3", "no-topic"))
    }
    votes = {"1": (FULL, FULL), "2": (FULL, SPLIT), "3": (FULL, FULL)}
    report, approved = audit.summarize(rows, votes)
    assert approved == {"1"}
    assert report["full"] == 1 and report["approved"] == 2 and report["graded"] == 3
    assert report["groups"]["held"]["total"]["all_three"]["both_yes"] == 1
    with pytest.raises(ValueError, match="Incomplete paired"):
        audit.summarize(rows, {"1": votes["1"]})


def test_masked_case_does_not_contain_routing_or_receipt_details():
    ref = dict(item="secret-key", app=54321, document="1" * 64, span="2" * 64)
    item = Item("secret-key", "I took a detour when it rained.")
    record = dict(
        key=item.key,
        request="a" * 64,
        review="b" * 64,
        proposal={"mechanic": "rain route"},
        checks=dict.fromkeys(audit.personal_reader.CHECKS, True),
        topic="position",
        outcome="supported",
    )
    tasks = [(item, "linked-cue", ref)]
    rows, cases, _ = audit.proposals("coverage", tasks, [record])
    (uid,) = rows
    assert set(cases[uid]) == {"id", "topic", "passage", "mechanic"}
    assert not set(cases[uid]) & {"verdict", "request", "checks", "app", "key"}
    assert audit.proposals("coverage", tasks, [record | dict(topic="tempo")])[0][uid] != rows[uid]
    with pytest.raises(ValueError, match="action check"):
        audit.proposals("coverage", tasks, [record | dict(outcome="no-topic")])


def example():
    seal = dict(
        strata={"linked-cue": 1, "person": 2},
        selected=dict(count=3),
        removed=dict(other=3),
        retained=dict(count=6),
    )
    rows = {"0" * 16: dict(stratum="person", verdict="supported", binding="2" * 64)}
    stages = {"personal-draft": 3, "personal-check": 1}
    estimate = dict(
        attempts=4,
        distinct_requests=4,
        status={"complete": 3, "unsettled": 1},
        peak_calls=0,
        off_peak_calls=3,
        non_stop=0,
        cached_tokens=5,
        prompt_tokens=8,
        generated_tokens=4,
        confirmed_cny="0.13",
        reserved_cny="0.03",
        upper_cny="0.16",
    )
    charge = dict(stages=stages, estimate=estimate, receipts="a" * 64)
    stats = dict(
        count=3,
        outcomes=dict(supported=1, transport=1, skipped=1),
        output="1" * 64,
        incremental=charge,
        strata={"linked-cue": {"skipped": 1}, "person": {"supported": 1, "transport": 1}},
    )
    return seal, stats, rows


def test_holds_are_billed_once_and_cannot_be_silently_dropped():
    seal, stats, rows = example()
    audit.reconcile(seal, stats, rows)
    for change in (
        {"reserved_cny": "0"},
        {"peak_calls": 1},
        {"upper_cny": "0.13"},
        {"status": {"complete": 4}},
        {"cached_tokens": 9},
        {"non_stop": 1},
    ):
        broken = copy.deepcopy(stats)
        broken["incremental"]["estimate"].update(change)
        with pytest.raises(ValueError, match="action expenses"):
            audit.reconcile(seal, broken, rows)
    with pytest.raises(ValueError, match="action stratum"):
        audit.reconcile(seal, stats, {k: dict(r, stratum="linked-cue") for k, r in rows.items()})
