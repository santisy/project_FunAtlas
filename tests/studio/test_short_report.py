"""Public and synthetic checks for the short-claim comparison."""

import json

import pytest

from research.data_recovery.short_report import (
    AUDIT,
    AUDITS,
    CRITICAL,
    PREVIOUS,
    READERS,
    Item,
    atomic,
    canonical,
    detail_check,
    detail_filter,
    digest,
    relations,
    request_digest,
    verify_short,
)


def test_detail_filter_requires_reason_pass_and_all_four_inclusive_scores():
    values = dict.fromkeys(CRITICAL, 0.80)
    assert detail_filter("ok", dict(values, topic=0.1))
    assert not detail_filter("truncated", values)
    for field in ("actor", "logic", "strength", "details"):
        assert not detail_filter("ok", {**values, field: 0.799})


@pytest.mark.parametrize(("original", "failure"), [("feature", "schema"), ("opinion", "shape")])
def test_repair_only_precedes_checks_and_does_not_override_a_veto(original, failure):
    item = Item("test", "The soil is damp after rain, so seedlings grow faster.")
    draft = dict(
        statement="One player notes that wet soil speeds up crop growth.",
        mechanic="crop growth",
        mode=original,
        topics=["tempo"],
        operation="soil is damp",
        consequence="seedlings grow faster",
        condition=None,
        response=None,
    )
    card, why, proof, prior = relations.resolve(item, canonical(draft).decode())
    assert card.mode == "rule" and prior == original
    before = dict(
        key=item.key,
        route="prioritize",
        draft=failure,
        outcome=failure,
        request=request_digest(atomic.draft_request(item)),
    )
    body = detail_check.body(item, card)
    values = dict.fromkeys(json.loads(body)["questions"], 0.9)
    values["mode"] = 0.4
    after = dict(
        before,
        original_mode=prior,
        draft=why,
        proposal=card.model_dump(),
        proof=proof,
        independent=dict(request=digest(body), scores=values),
        outcome="low-mode",
    )
    verify_short(item, before, after)
    with pytest.raises(ValueError, match="veto"):
        verify_short(item, before, dict(after, outcome="low-topic"))
    with pytest.raises(ValueError, match="Repair"):
        verify_short(item, dict(before, outcome="actor"), after)
    with pytest.raises(ValueError, match="repair"):
        verify_short(item, before, dict(after, proposal=dict(after["proposal"], mode="played")))


def test_public_seals_counts_and_ungraded_holds_reconcile():
    report = json.loads((AUDITS / "short-results.json").read_bytes())
    assert digest((AUDITS / "short.json").read_bytes()) == report["sha256"]["audit"] == AUDIT
    before = (AUDITS / "operational-results.json").read_bytes()
    assert digest(before) == report["sha256"]["previous"] == PREVIOUS
    assert report["sha256"]["readers"] == READERS
    paired = report["previous_passes"]
    tables = paired["agreement"]
    assert tables["all"] == json.loads(before)["audit"]["passed"]["agreement"]
    for method, n in (("quick", 117), ("reason", 38)):
        assert sum(paired["verdicts"][method].values()) == 120
        assert paired["verdicts"][method]["ok"] == tables[method]["support"]["n"] == n
    assert tables["reason_and_details"]["support"]["n"] == 30
    assert tables["reason_and_details"]["support"]["both_no"] == 0
    for endpoint, stats in tables["reason_and_details"].items():
        for field in ("both_yes", "primary_only", "secondary_only", "both_no"):
            assert stats[field] <= tables["reason"][endpoint][field]
    groups = report["by_original_mode"]
    assert sum(report["drafts"].values()) == 1080
    assert sum(v["proposed"] for v in groups.values()) == report["drafts"]["proposed"] == 522
    assert sum(v["reviewed"] for v in groups.values()) == sum(report["review"].values()) == 256
    assert sum(report["vetoes"].values()) + sum(report["review"].values()) == 522
    audit = report["audit"]
    for name, n in (("held", 30), ("passed", 70), ("added", 5), ("unchanged", 65)):
        for endpoint, stats in audit[name]["agreement"].items():
            assert (
                stats["n"]
                == n
                == stats["both_yes"]
                + stats["primary_only"]
                + stats["secondary_only"]
                + stats["both_no"]
            )
            for dim in ("mode", "outcome", "passage_label"):
                assert (
                    sum(part[endpoint] for part in audit[name]["both_yes_by_" + dim].values())
                    == stats["both_yes"]
                )
    for endpoint, stats in audit["passed"]["agreement"].items():
        for field in ("both_yes", "primary_only", "secondary_only", "both_no"):
            assert stats[field] == sum(
                audit[g]["agreement"][endpoint][field] for g in ("unchanged", "added")
            )
    assert (
        report["drafts"]["proposed"]
        - report["review"]["supported"]
        - audit["held"]["agreement"]["support"]["n"]
        == 422
    )
    assert (
        sum(report["topics_on_passes_with_joint_claim_and_neither_fields"].values())
        == audit["passed"]["fields_given_both_claim"]["both_no"]
        == 16
    )
