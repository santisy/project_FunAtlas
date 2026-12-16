"""Offline checks on the sealed study. No model credentials, vector index or ledger needed."""

import json

import pytest

from funatlas.studio.depth import current_pack
from scripts.studio import v4_dialogue_audit as audit
from scripts.studio import v4_dialogue_collect as capture
from scripts.studio import v4_dialogue_resume as resume
from scripts.studio.v4_dialogue_cases import CASES


def test_replay_rejects_changed_questions_before_using_a_cache(tmp_path, monkeypatch):
    copy = tmp_path / capture.QUESTIONS.name
    copy.write_bytes(capture.QUESTIONS.read_bytes() + b"\n")
    monkeypatch.setattr(capture, "QUESTIONS", copy)
    with pytest.raises(ValueError, match="Changed questions"):
        capture.registration()


def test_rejected_plans_are_terminal_and_bound_to_both_inputs(tmp_path):
    file = tmp_path / "plans.json"
    original = (capture.ROOT / "plans.json").read_bytes()
    file.write_bytes(original)

    def no_call(*_):
        pytest.fail("An attempted question was sent again")

    capture.collect(no_call, file)
    assert file.read_bytes() == original
    records = capture.read(file)
    case = capture.rank.load_cases(capture.QUESTIONS, True)[7]
    request = capture.brief(case)
    key, result = capture.checked_plan(request, records)
    assert result is None
    records[key]["receipts"][1]["input_sha256"] = records[key]["receipts"][0]["input_sha256"]
    with pytest.raises(ValueError, match="input mismatch"):
        capture.checked_plan(request, records)


def test_archived_rank_checks_detect_changed_targets_scores_and_unknown_keys():
    pack = current_pack()
    report = capture.read(capture.ROOT / "dev-v03.json")
    audit.seen_questions(pack, report)
    report["summary"]["all"]["legacy"]["hit5"] += 1
    with pytest.raises(ValueError, match="Recomputed rank summary"):
        audit.seen_questions(pack, report)
    row = report["rows"][0]
    row["rankings"]["legacy"][0] = "unknown-record"
    with pytest.raises(ValueError, match="unknown or oversized"):
        audit.seen_questions(pack, report)
    row["target"] = "unknown-record"
    with pytest.raises(ValueError, match="target changed"):
        audit.seen_questions(pack, report)


def test_resume_preserves_the_initial_reset_and_skips_only_dependent_turns():
    records = capture.read(audit.CONSULT / "turns.json")
    first = {key: records[key] for key in ("version", "account", "unknown")}
    pending = list(resume.remaining(CASES, first))
    assert pending[0] == ("version", ["opening"]) and pending[1][0] == "fresh"
    first["opening"] = records["opening"]
    assert list(resume.remaining(CASES, first)) == pending[1:]
    first["unknown"] = first["unknown"][:1]
    with pytest.raises(ValueError, match="Incomplete study prefix"):
        list(resume.remaining(CASES, first))


def test_first_session_calls_can_be_rejected_but_never_turned_into_proposals():
    rows = capture.read(audit.CONSULT / "turns.json")["opening"]
    request = audit.Request(**rows[0]["request"])
    failed = rows[0]["failed"]
    assert audit.failed_turn(None, "opening", request, [], failed) == "empty_searches_twice"
    failed["invalid"][0]["searches"] = ["new instruction"]
    with pytest.raises(ValueError, match="Different planner failure"):
        audit.failed_turn(None, "opening", request, [], failed)


def test_masked_rating_agreement_and_public_meter_are_checked_separately():
    assert audit.ratings() == capture.read(audit.CONSULT / "ratings.json")
    first = capture.read(audit.CONSULT / "review.json")
    second = capture.read(audit.CONSULT / "review-2.json")
    second["panels_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="Different panels"):
        audit.agreement(first, second)
    rows = json.loads((audit.CONSULT / "turns.json").read_bytes())["version"]
    receipt = rows[0]["response"]["receipts"][0]
    with pytest.raises(ValueError, match="Reused billed request"):
        audit.reconcile([receipt, receipt])
    with pytest.raises(ValueError, match="projection differs"):
        audit.reconcile([receipt])
