"""Check the sealed routing study with no provider account, network, or review text."""

import json
from pathlib import Path

import pytest

from research.data_recovery import routing as policy
from research.data_recovery import screen_report as report
from research.data_recovery.filter_draw import PUBLIC
from research.data_recovery.receipts import digest


@pytest.mark.parametrize(
    "useful,noise,expected",
    [
        (0.06, 0.55, "defer"),
        (0.0600001, 0.55, "retain"),
        (0.059, 0.549999, "retain"),
        (0.5, 0.1, "prioritize"),
    ],
)
def test_inclusive_dual_threshold(useful, noise, expected):
    row = {
        "probabilities": {"useful": useful, "noise": noise, "uncertain": 1 - useful - noise},
        "action": "retain",
    }
    assert policy.scheduling(row, audit=False) == expected


def test_audit_does_not_discard_or_authorize_blocked_items():
    rows = [
        dict(
            request=digest(str(n).encode()),
            probabilities={"useful": 0.01, "noise": 0.97, "uncertain": 0.02},
            action="defer",
        )
        for n in range(100)
    ]
    assert {policy.scheduling(x) for x in rows} == {"defer", "audit"}
    assert all(policy.scheduling(x, audit=False) == "defer" for x in rows)
    assert policy.scheduling({"probabilities": None, "action": "invalid"}) == "hold"
    assert policy.scheduling({**rows[0], "action": "blocked"}) == "hold"


def test_confirmation_thresholds_are_joint():
    base = dict(input=1080, hold=0, useful=400, defer=100, noise_deferred=90, misses=4)
    assert policy.passed(base)
    for failure in (
        dict(hold=1),
        dict(useful=0),
        dict(defer=0),
        dict(input=1079),
        dict(noise_deferred=89),
        dict(misses=5),
    ):
        assert not policy.passed({**base, **failure})


def test_finite_sample_upper_bound():
    assert report.upper(0, 0) is None
    assert report.upper(0, 414) == pytest.approx(0.00720995098)
    assert report.upper(1, 10) == pytest.approx(0.3941633024)
    assert report.upper(7, 7) == 1
    with pytest.raises(ValueError):
        report.upper(2, 1)


def test_vote_identity_and_values(tmp_path: Path):
    p = tmp_path / "rating.tsv"
    p.write_text("id\tvalue\treason\na\tuseful\tOne action\nb\tuncertain\tMissing condition\n")
    assert report.load_votes(p, ["a", "b"]) == {"a": "useful", "b": "uncertain"}
    with pytest.raises(ValueError):
        report.load_votes(p, ["b", "a"])
    p.write_text("id\tvalue\treason\na\tunsure\tUnknown\n")
    with pytest.raises(ValueError):
        report.load_votes(p, ["a"])


def test_source_free_development_replay():
    rows = report.read_public("study")
    result = report.summarize(rows)
    assert len(rows) == 720
    assert result == json.loads((PUBLIC / "study-results.json").read_bytes())["results"]
    all_rows = result["all"]["strategies"]
    assert all_rows["signal_only"]["misses"] == 131
    assert all_rows["initial"]["defer"] == 7
    assert all_rows["revised"]["defer"] == 59
    assert all_rows["revised"]["misses"] == 0
