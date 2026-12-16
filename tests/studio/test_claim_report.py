"""Public and synthetic checks for the initial blind claim audit."""

import json

import pytest

from research.data_recovery.claim_report import (
    AUDIT,
    AUDITS,
    CLAIM_READINGS,
    ENDPOINTS,
    agreement,
    audit_groups,
    digest,
    illustration,
    ratings,
)

HEADER = b"id\tsupport\tuseful\tfields\treason\n"


def test_join_independent_readings_before_counting_conjunctions():
    a = ratings(HEADER + b"x\t1\t0\t1\tprivate\ny\t1\t1\t0\tprivate\n", {"x", "y"})
    b = ratings(HEADER + b"y\t1\t1\t1\tprivate\nx\t0\t1\t1\tprivate\n", {"x", "y"})
    votes = {k: (a[k], b[k]) for k in a}
    table = agreement(votes, votes)
    assert table["fields"]["both_yes"] == 1
    assert table["supported_and_useful"]["both_no"] == 1
    assert table["all_three"]["secondary_only"] == 1
    assert "private" not in json.dumps(table)
    scores = {
        "x": dict(play=0.5, support=0.8, tag_loss=0.4),
        "y": dict(play=0.6, support=0.5, tag_loss=0.5),
    }
    filtered = illustration(votes, scores, votes)
    assert filtered["play_and_support"]["all_three"]["n"] == 2
    assert filtered["all_questions"]["all_three"]["n"] == 1
    assert filtered["all_questions"]["all_three"]["secondary_only"] == 1


def test_reject_missing_duplicate_and_nonbinary_votes():
    row = b"x\t1\t0\t1\tprivate\n"
    with pytest.raises(ValueError, match="Unpaired"):
        ratings(HEADER + row, {"x", "y"})
    with pytest.raises(ValueError, match="repeated"):
        ratings(HEADER + row * 2, {"x"})
    with pytest.raises(ValueError, match="Invalid claim"):
        ratings(HEADER + row.replace(b"0", b"2"), {"x"})
    with pytest.raises(ValueError, match="Invalid passage"):
        ratings(b"id\tvalue\treason\nx\tunknown\tprivate\n", {"x"}, passage=True)


def test_recreate_draw_and_reject_changed_card_or_stratum():
    rows = {"x": {"checked": {"topics": ["tempo"]}, "verdict": "truncated"}}
    ident = digest(b"FunAtlas/audit/development/blind/x")[:16]
    mapping = [{"id": ident, "key": "x", "group": "held"}]
    packet = [{"id": ident, "passage": "example", "topics": ["tempo"]}]
    args = {"x": "example"}, rows, mapping, packet, {"held": 1}
    assert audit_groups(*args) == {"held": {"x"}}
    packet[0]["topics"] = ["loss"]
    with pytest.raises(ValueError, match="Packet"):
        audit_groups(*args)
    mapping[0]["group"] = "passed"
    with pytest.raises(ValueError, match="Draw"):
        audit_groups(*args)


def test_public_stage_totals_and_audit_reconcile():
    seal = (AUDITS / "development.json").read_bytes()
    results = json.loads((AUDITS / "development-results.json").read_bytes())
    assert results["sha256"]["audit"] == digest(seal) == AUDIT
    assert results["sha256"]["claim_readers"] == CLAIM_READINGS
    stages = results["stages"]
    labels = results["passage_labels"]
    assert sum(stages["draft"].values()) == sum(labels["input"].values()) == 720
    assert (
        sum(stages["check"].values())
        == stages["draft"]["proposed"]
        == sum(labels["proposed"].values())
    )
    assert (
        sum(stages["verdict"].values()) == stages["check"]["ok"] == sum(labels["checked"].values())
    )
    assert stages["verdict"]["supported"] == sum(labels["passed"].values()) == 325
    assert labels["passed"] == {"useful": 222, "uncertain": 73, "noise": 30}
    audit = results["audit"]
    for name, size in json.loads(seal)["counts"].items():
        table = audit[name]["agreement"]
        by_label = audit[name]["by_label"].values()
        assert sum(group["n"] for group in by_label) == sum(audit[name]["verdict"].values()) == size
        assert (
            sum(group["both_claim"] for group in by_label)
            == table["supported_and_useful"]["both_yes"]
        )
        assert sum(group["both_all"] for group in by_label) == table["all_three"]["both_yes"]
        assert set(table) == set(ENDPOINTS)
        for data in table.values():
            assert data["both_yes"] + data["both_no"] == data["agree"]
            assert (
                data["agree"] + data["primary_only"] + data["secondary_only"] == data["n"] == size
            )
    for endpoint, table in results["pooled_agreement"].items():
        for field in ("both_yes", "both_no", "primary_only", "secondary_only", "n"):
            assert table[field] == sum(a["agreement"][endpoint][field] for a in audit.values())
    assert audit["passed"]["agreement"]["all_three"]["both_yes"] == 56
    assert audit["held"]["agreement"]["all_three"]["both_yes"] == 10
