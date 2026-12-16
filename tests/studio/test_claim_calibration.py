"""Synthetic receipt and panel checks. These tests need no private inputs."""

import json
from decimal import Decimal

import pytest

from research.data_recovery.calibration_report import (
    FOLDER,
    TRIALS,
    Item,
    canonical,
    digest,
    summarize,
    verify,
)


def test_readers_are_joined_by_id_and_technical_failures_stay_visible():
    yes, unsupported, vague = (1, 1, 1), (0, 0, 1), (0, 1, 0)
    votes = {
        "case-a": (yes, unsupported),
        "case-b": (unsupported, unsupported),
        "control-a": (vague, yes),
        "control-b": (yes, yes),
    }
    groups = {"unresolved": {"case-a", "case-b"}}
    rows = [
        {"key": "control-a", "verdict": "supported"},
        {"key": "case-b", "verdict": "ok"},
        {"key": "case-a", "verdict": "fact"},
        {"key": "control-b", "verdict": "truncated"},
    ]
    report = summarize(rows, votes, groups)
    assert report["passed"] == dict(
        n=2,
        both_yes=0,
        both_no=1,
        primary_only=0,
        secondary_only=1,
        both_no_support=1,
        both_no_utility=0,
    )
    assert report["passed_unresolved"]["n"] == 1
    assert report["technical_failures"]["both_yes"] == 1
    assert report["withheld_reasons"] == {"fact": 1, "truncated": 1}
    assert "case-a" not in json.dumps(report)
    with pytest.raises(ValueError, match="Unpaired"):
        summarize(rows[:-1] + rows[:1], votes, groups)


def test_replay_checks_utf8_bytes_and_exact_receipt_set():
    item = Item("example", "灯 glows")
    row = dict(
        key=item.key,
        request="sample",
        entry={},
        witness=dict(start=4, end=9, sha256=digest(b"glows")),
    )
    raw = canonical(row) + b"\n"
    calls = {"sample": None}
    verify([row], [item], raw, calls)
    with pytest.raises(ValueError, match="receipt"):
        verify([row], [item], raw, {**calls, "unrelated": None})
    with pytest.raises(ValueError, match="replay"):
        verify([{**row, "position": 0}], [item], raw, calls)
    row["witness"]["start"] = 2
    with pytest.raises(ValueError, match="span"):
        verify([row], [item], canonical(row) + b"\n", calls)


def test_public_aggregates_reconcile_without_private_inputs():
    report = json.loads((FOLDER / "calibration-results.json").read_bytes(), parse_float=Decimal)
    trials = report["trials"]
    assert set(trials) == set(TRIALS)
    panel = report["panel"]["all"]
    assert (panel["n"], panel["both_yes"], panel["both_no"]) == (120, 86, 25)
    for trial in trials.values():
        passed = trial["passed"]
        assert passed["n"] + sum(trial["withheld_reasons"].values()) == panel["n"]
        assert passed["n"] == sum(
            passed[k] for k in ("both_yes", "primary_only", "secondary_only", "both_no")
        )
        for field in panel:
            assert trial["passed_unresolved"][field] <= passed[field]
            assert passed[field] + trial["technical_failures"][field] <= panel[field]
    for field in ("distinct", "estimated_cny"):
        assert sum(t["receipts"][field] for t in trials.values()) == report["receipts"][field]
