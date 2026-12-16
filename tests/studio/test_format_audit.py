"""Masked secondary readings never inherit the original writer's status."""

from types import SimpleNamespace

import pytest

from research.data_recovery import format_audit as study
from research.data_recovery import public_audit


def test_read_every_success_mixed_with_fresh_holds():
    pool = {str(i): "supported" if i < 389 else "scope" for i in range(630)}
    panels = study.ordering("demo", pool)
    assert panels == study.ordering("demo", dict(reversed(list(pool.items()))))
    sample = [k for group in panels.values() for k in group]
    assert len(sample) == len(set(sample)) == 389 + 389 // 4
    assert {str(i) for i in range(389)} <= set(sample)
    assert max(map(len, panels.values())) <= 240


def test_approved_rule_proposal_hides_all_feedback():
    card = dict(
        statement="One player says that the ferry fare depends on the season.",
        mode="rule",
        topics=["economy"],
        mechanic="ferry fare",
    )
    obj = SimpleNamespace(key="private", passage="Fares vary with the time of year.")
    origin = dict(key="private")
    status = dict(key="private", proposal=card, outcome="supported")
    packets, mapping = study.assemble("demo", "review", [(obj, origin)], [status])
    row = packets["demo-1"][0]
    assert set(row) == {
        "passage",
        "mode",
        "statement",
        "topics",
        "mechanic",
        "condition",
        "response",
        "id",
    }
    assert len(mapping) == 1 and row["id"] != "private"
    with pytest.raises(ValueError, match="Misplaced"):
        study.assemble("demo", "review", [(obj, origin)], [dict(status, key="another")])


def test_never_assign_a_vote_to_an_unsampled_control():
    grades = {"k": ((1, 0, 1, 0, 0), (1, 1, 1, 1, 1))}
    raw = study.encode({"k": "supported", "v": "held"}, grades)
    rows = public_audit.parse_table(raw, study.HEADER)
    assert public_audit.score_pair(rows["k"]) == grades["k"]
    assert rows["v"]["a_support"] == "-"


def test_development_counts_are_conditional_and_separate_from_releases():
    from research.data_recovery import format_report

    doc = format_report.render()
    assert "| 8,192 | 831 | 320 | 11 | 10 | 9 |" in doc
    assert "| 512 | 61 | 61 | 53 | 44 | 37 |" in doc
    assert "No record is released" in doc
