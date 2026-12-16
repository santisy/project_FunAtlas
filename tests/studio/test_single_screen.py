"""The release alternative needs every Flash check and only the initial Decision request."""

from copy import deepcopy

import pytest

from research.data_recovery import single_screen as method
from research.data_recovery import transport

REF = dict(item="example", cohort="candidate", route="prioritize", request="1" * 64)
CARD = dict(
    statement="One player says that the bridge fee depends on the time of day.",
    topics=["economy"],
    mode="rule",
    mechanic="bridge crossing fee",
    condition=None,
    response=None,
)
READY = dict(
    key="example",
    screen=REF["request"],
    request="2" * 64,
    final_request="3" * 64,
    proposal=CARD,
    checked=CARD,
    proof=[{}, {}],
    outcome="supported",
    draft="proposed",
    reread=dict(decision="ok", request="4" * 64, topics=["economy"], mode="rule"),
    scope=dict(
        verdict="ok", request="5" * 64, checks=dict.fromkeys(method.entailment.CRITERIA, "yes")
    ),
)


def test_registration_and_distinct_provider_receipts():
    assert method.method()["parent"] == method.PARENT
    assert len(method.digests(READY)) == 5
    method.validate(REF, READY, "priority")
    method.validate(dict(REF, route="retain"), READY, "control")


@pytest.mark.parametrize(
    "variant",
    [
        "disagreement",
        "missing_scope",
        "receipt",
        "classification",
        "transport",
        "missing_check",
        "wrong_tag",
        "control",
        "different",
        "held",
    ],
)
def test_unreviewed_or_forged_state(variant):
    row = deepcopy(READY)
    ref = dict(REF)
    match variant:
        case "disagreement":
            row["reread"]["decision"] = "mode"
        case "missing_scope":
            del row["scope"]["checks"]["meaning"]
        case "receipt":
            row["request"] = row["scope"]["request"]
        case "classification":
            row["independent"] = {"scores": []}
        case "transport":
            row["hold"] = {"stage": "reread"}
        case "missing_check":
            del row["checked"]
        case "wrong_tag":
            row["checked"] = dict(CARD, topics=["clarity"])
        case "control":
            ref["route"] = "audit"
        case "different":
            row["key"] = "another"
        case "held":
            ref["cohort"] = "study"
    with pytest.raises(ValueError):
        method.validate(ref, row, "priority")


@pytest.mark.parametrize(
    "stage,expected",
    [
        ("draft", "skipped"),
        ("reread", "reread-topic"),
        ("transport", "transport"),
        ("scope", "scope-meaning"),
        ("failure", "transport"),
        ("pass", "supported"),
    ],
)
def test_stop_without_retry_at_each_stage(monkeypatch, stage, expected):
    steps = []

    def first(ledger, client, cache, ref, *, first_only):
        assert client is None and first_only and ref is REF
        steps.append("first")
        return dict(
            key=REF["item"],
            screen=REF["request"],
            request=READY["request"],
            final_request=READY["final_request"],
            proof=[{}, {}],
            proposal=CARD,
            outcome="skipped" if stage == "draft" else "review",
        )

    def second(cache, item, card):
        steps.append("reread")
        if stage == "transport":
            raise transport.Unresolved("reread", "8" * 64, "unsettled")
        return dict(READY["reread"], decision="topic" if stage == "reread" else "ok")

    def scope(cache, item, card):
        steps.append("scope")
        if stage == "failure":
            return dict(verdict="transport", hold={"status": "unsettled"})
        return dict(READY["scope"], verdict="meaning" if stage == "scope" else "ok")

    monkeypatch.setattr(method.transport, "assess", first)
    monkeypatch.setattr(method.reread, "read", second)
    monkeypatch.setattr(method.entailment, "check", scope)
    monkeypatch.setattr(method, "resolve", lambda r: {"passage": "Synthetic case"})
    result = method.assess(None, None, REF)
    assert result["outcome"] == expected
    method.validate(REF, result, "priority")
    assert len(steps) == {"draft": 1, "reread": 2, "transport": 2}.get(stage, 3)


def test_forbid_early_processing_of_original_exposed_windows():
    for wave, pool in (("coverage", "fresh"), ("depth", "older"), ("unknown", "fresh")):
        with pytest.raises(ValueError, match="wave"):
            method.frame(wave, pool, 1, 2)


def test_altered_blind_reader_labels_cannot_pass_on_decision_alone():
    for change in [dict(mode="played"), dict(topics=["clarity"])]:
        with pytest.raises(ValueError):
            method.validate(REF, dict(READY, reread=dict(READY["reread"], **change)), "priority")
    with pytest.raises(ValueError):
        method.validate(REF, dict(READY, proof=[]), "priority")
