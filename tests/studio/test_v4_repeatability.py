"""Agreement and quality are separate. A repeated response file is not a new observation."""

from copy import deepcopy

import pytest

from scripts.studio.field.repeatability import NAMES, baseline, compare, scores


def test_same_decision_different_reason_and_invalid_responses():
    labels = dict(a="pass", b="hold", c="pass", d="hold")
    runs = dict(
        zip(
            NAMES,
            [
                dict(a="pass", b="pass", c="pass", d="label"),
                dict(a="pass", b="scope", c="incomplete", d="scope"),
                dict(a="pass", b="pass", c="incomplete", d="unsupported"),
            ],
            strict=True,
        )
    )
    result = compare(labels, runs)
    assert result["accepted_times"] == [1, 1, 1, 1]
    assert result["unstable"] == 2
    assert result["all_valid"] == 3 and result["unstable_all_valid"] == 1
    assert result["flips"]["original_to_repeat_1"] == {"newly_accepted": 0, "withheld": 2}
    assert result["policies"]["majority"] == {
        "kept": 2,
        "usable": 1,
        "lost": 1,
        "errors": 1,
        "precision": 0.5,
    }
    assert result["policies"]["unanimous"]["precision"] == 1
    del runs[NAMES[-1]]["a"]
    with pytest.raises(ValueError, match="misordered"):
        compare(labels, runs)


def test_charges_are_repeated_only_for_actual_new_receipts():
    original = baseline()[:1]
    label = {original[0]["key"]: "pass"}
    repeats = {name: deepcopy(original) for name in NAMES[1:]}
    with pytest.raises(ValueError, match="Reused"):
        scores(original, repeats, label)
    for i, name in enumerate(NAMES[1:]):
        repeats[name][0]["calls"][0]["requested_at"] = f"2026-12-16T00:0{i}:00Z"
    result = scores(original, repeats, label)
    assert result["additional_cny"] == pytest.approx(
        2 * result["cost"]["repeat_1"]["estimated_cny"]
    )
    repeats[NAMES[-1]][0]["calls"][0]["input_sha256"] = "a" * 64
    with pytest.raises(ValueError, match="Different input"):
        scores(original, repeats, label)
