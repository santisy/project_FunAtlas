"""The nested comparison cannot change the original hold, erase a refusal or infer an approval."""

import copy

import pytest

from research.data_recovery import entailment, index_ablation


def trial(k, reason, *, passes=True):
    record = dict(key=k, outcome=reason, proposal={"draft": True})
    if reason == "supported":
        record["checked"] = record["proposal"]
    check = dict(
        key=k,
        original=reason,
        outcome="supported" if passes else "reread-topic",
        reread={"decision": "ok" if passes else "topic"},
    )
    if passes:
        check.update(scope=dict(verdict="ok", checks={x: "yes" for x in entailment.CRITERIA}))
    return dict(item=k), record, check


def test_disjoint_frames_and_stable_control_subset():
    segments = [set(range(start, start + count)) for start, count in index_ablation.PARTS.values()]
    assert not segments[0] & segments[1] and list(map(len, segments)) == [11, 8]
    data = [
        trial(1, "supported"),
        trial(2, "low-mode"),
        trial(3, "low-topic", passes=False),
        (dict(item=4), dict(key=4, outcome="transport"), None),
        trial(5, "low-value"),
        trial(6, "low-scope"),
    ]
    unchanged = copy.deepcopy(data)
    cases, outputs, counts = index_ablation.matched(*zip(*data, strict=True))
    assert [r["item"] for r in cases] == [2, 3, 5, 6]
    assert [r["key"] for r in outputs if "checked" in r] == [2, 5, 6]
    assert counts == dict(screened=6, control=1, alternative=4, continued=4, extra=3)
    assert data == unchanged


def test_missing_or_mixed_observations_and_partial_approval_never_count():
    ref, record, out = trial("game", "low-scope")
    for invalid in (
        None,
        dict(out, key="other"),
        dict(out, original="supported"),
        dict(out, scope=dict(verdict="ok", checks={})),
        dict(out, hold={}),
    ):
        with pytest.raises(ValueError):
            index_ablation.matched([ref], [record], [invalid])
    for status in ("transport", "no-scores", "skipped", "topic", "reread-mode"):
        with pytest.raises(ValueError):
            index_ablation.matched(
                [ref], [dict(record, outcome=status)], [dict(out, original=status)]
            )
