"""Follow-up writer, provenance and paired-study controls with scripted replies."""

import json
from copy import deepcopy
from hashlib import sha256

import pytest

from funatlas.flash import payload, request_digest
from funatlas.studio import design_dialogue as dialog
from funatlas.studio.engine import encode, generate
from scripts.studio import v4_constraints as study
from scripts.studio.host import digest
from scripts.studio.v4_dialogue_live import validate_receipts
from tests.studio.test_v4_dialogue import BASE, Script

REPLY = {**BASE, "revision": "The previous suggestion needs another input, so discard it."}


def test_followup_policy_is_bounded_and_does_not_touch_prior_calls():
    assert sha256(dialog.WRITE.encode()).hexdigest() == (
        "c78ad5ac051f9becc19597fd9d0834f07080f311938cdb8b2de7fd8ce87b9e11"
    )
    assert len(dialog.FOLLOWUP) <= len(dialog.WRITE)
    for intent in ["design", "rules", "source"]:
        assert dialog.writer_prompt({"turn": 1, "intent": intent}) == dialog.WRITE
    assert dialog.writer_prompt({"turn": 2, "intent": "source"}) == dialog.WRITE
    for intent in ["design", "rules"]:
        assert dialog.writer_prompt({"turn": 5, "intent": intent}) == dialog.FOLLOWUP
    assert dialog.WRITE.split("Evidence may", 1)[1] == dialog.FOLLOWUP.split("Evidence may", 1)[1]


def test_both_writer_attempts_use_the_current_policy_and_reject_stale_digest():
    data = study.context(study.cases()["airship"])
    bills = []
    result = generate(
        Script(BASE, REPLY),
        bills,
        "answer",
        dialog.writer_prompt(data),
        data,
        dialog.Decision,
        1700,
        require_questions=True,
        retry_extra=dialog.WRITE_REPAIR,
    )
    assert result.revision and len(bills) == 2
    rows = [r.model_dump() for r in bills]
    validate_receipts(rows, "answer", data)
    stale = payload(dialog.WRITE, encode(data), output="json_object", limit=1700)
    rows[0]["input_sha256"] = request_digest(stale)
    with pytest.raises(ValueError, match="input mismatch"):
        validate_receipts(rows, "answer", data)


@pytest.mark.parametrize("arm", study.ARMS)
def test_fixture_cannot_expose_the_expected_answer_or_invent_a_source(arm):
    row = study.cases()["station"]
    changed = {**row, "check": "An answer key must never enter either condition."}
    assert study.context(row) == study.context(changed)
    invented = {**REPLY, "references": [{"key": "unseen", "connection": "What changed?"}]}
    model = Script(invented, invented)
    assert study.decision(model, changed, arm) is None
    assert len(model.calls) == 2
    for stage, data in model.calls:
        assert stage == "answer" and data["turn"] == 2 and data["evidence"] == []
        assert data["game"] == row["brief"] and data["ask"] == row["followup"]
        assert data["previous_suggestion"] == row["previous"]
        assert changed["check"] not in encode(data)


def test_masked_pairs_are_balanced_and_receipts_are_replayed_strictly(tmp_path):
    count = len(study.cases())
    results = tmp_path / "experiment"
    study.run(Script(*([REPLY] * (count * 2))), results)
    raw = json.loads((results / "study.json").read_bytes())
    panels = json.loads((results / "panels.json").read_bytes())
    assert study.panels(raw) == panels
    assert "input_sha256" not in str(panels) and raw["seed"] not in str(panels)
    assert (
        sum(arms[0] == "original" for arms in study.assignment(raw["seed"]).values()) == count // 2
    )
    review = {
        "panels_sha256": digest(panels),
        "cases": {
            key: {side: {"passes": [False] * 4, "note": "Fixture."} for side in study.SIDES}
            for key in panels["cases"]
        },
    }
    assert study.score(raw, review)["pairs"] == count
    forged = deepcopy(raw)
    forged["responses"]["harbor"]["original"][0]["input_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="Changed request"):
        study.score(forged, review)
    review["cases"]["trail"]["right"]["passes"][0] = "pass"
    with pytest.raises(ValueError, match="Incomplete review"):
        study.score(raw, review)


ISSUE = {
    "bound": "Only six units are usable.",
    "verdict": "reject",
    "problem": "The treatment spends more than the fixed allowance.",
}
OK = {"bound": "The budget is fixed.", "verdict": "allow"}


def checked(*results):
    from scripts.studio.v4_dialogue_live import validate_writing

    data = study.context(study.cases()["airship"])
    model = Script(*results)
    bills = []
    final = dialog.write_decision(model, bills, data)
    rows = [r.model_dump(mode="json") for r in bills]
    assert validate_writing(rows, data, final) == (final == dialog.abstention())
    return data, model, rows, final


def test_discarded_draft_repaired_once_without_reference_data_or_history_mutation():
    from scripts.studio.v4_dialogue_live import validate_writing

    first = {**REPLY, "answer": "Assume unlimited funds."}
    data, model, rows, final = checked(first, ISSUE, REPLY, OK)
    assert [r["stage"] for r in rows] == ["answer", "feasibility"] * 2
    assert "discarded" not in rows[-1]
    assert rows[1]["discarded"]["draft"]["answer"] == first["answer"]
    assert "references" not in rows[1]["discarded"]["draft"]
    assert final.answer == REPLY["answer"] and "rejected_condition" not in data
    assert model.calls[2][1] == {
        **data,
        "rejected_condition": ISSUE["bound"] + " " + ISSUE["problem"],
    }
    assert "evidence" not in model.calls[1][1] and "pins" not in model.calls[1][1]
    for field in ["answer", "revision"]:
        forged = deepcopy(rows)
        forged[1]["discarded"]["draft"][field] = "This was changed."
        with pytest.raises(ValueError, match="input mismatch"):
            validate_writing(forged, data, final)
    with pytest.raises(ValueError):
        validate_writing(rows[:-1], data, final)
    with pytest.raises(ValueError):
        validate_writing(rows, data, final.model_copy(update={"answer": "Different advice."}))


def test_second_failure_returns_an_explicit_abstention_and_cannot_be_replayed_as_success():
    from scripts.studio.v4_dialogue_live import validate_writing

    data, _, rows, result = checked(REPLY, ISSUE, REPLY, ISSUE)
    assert result == dialog.abstention() and result.status == "clarify"
    assert result.experiment is None and not result.references and rows[-1]["discarded"]
    with pytest.raises(ValueError, match="Rejected advice escaped"):
        validate_writing(rows, data, dialog.Decision.model_validate(REPLY))
    _, _, invalid, withheld = checked(REPLY, {"invalid": True}, {})
    assert invalid[-1]["discarded"]["problem"] == dialog.UNCHECKED
    assert withheld == result


def test_checker_does_not_receive_evidence_or_source_excerpts():
    data = study.context(study.cases()["market"])
    data["evidence"] = [{"key": "real-key", "statement": "Record text excluded from the checker."}]
    cite = {"key": "real-key", "connection": "How might the trade affect play?"}
    model = Script(
        {**REPLY, "answer": "Repeat. " + data["evidence"][0]["statement"], "references": [cite]}, OK
    )
    result = dialog.write_decision(model, [], data)
    assert result.references[0].excerpt == data["evidence"][0]["statement"]
    assert "real-key" not in str(model.calls[-1]) and "Record text" not in str(model.calls[-1])


def test_writer_repair_fits_existing_budget_even_with_escaped_characters():
    field = encode({"rejected_condition": "x" * 370})
    assert len(dialog.REWRITE) + len(field) <= len(dialog.WRITE)
    assert not dialog.needs_check(
        {**study.context(study.cases()["market"]), "turn": 1},
        dialog.Decision.model_validate(REPLY),
    )


def test_masked_checked_study_hides_rejections_and_scores_abstentions_as_failures(tmp_path):
    batch = "checked"
    answers = []
    for i, _ in enumerate(study.cases(batch)):
        current = [REPLY, ISSUE, REPLY, ISSUE] if i == 0 else [REPLY, OK]
        answers.extend([REPLY, *current] if i % 2 == 0 else [*current, REPLY])
    results = tmp_path / batch
    study.run(Script(*answers), results, batch=batch)
    raw = json.loads((results / "study.json").read_bytes())
    shown = study.panels(raw)
    first = next(iter(shown["cases"]))
    failed = next(side for side in study.SIDES if shown["cases"][first][side] is None)
    assert ISSUE["problem"] not in str(shown)
    review = {
        "panels_sha256": digest(shown),
        "cases": {
            key: {side: {"passes": [False] * 4, "note": "Fixture."} for side in study.SIDES}
            for key in shown["cases"]
        },
    }
    assert study.score(raw, review)["pairs"] == len(study.cases(batch))
    review["cases"][first][failed]["passes"][0] = True
    with pytest.raises(ValueError, match="failed call"):
        study.score(raw, review)
    raw["responses"][first]["followup"][1]["stage"] = "answer"
    with pytest.raises(ValueError, match="Unexpected call"):
        study.panels(raw)


def test_reviewer_rejection_must_be_explicit_and_input_bound():
    from scripts.studio.v4_dialogue_live import validate_writing

    for raw in [{**ISSUE, "verdict": "allow"}, {**OK, "verdict": "reject"}]:
        with pytest.raises(ValueError, match="concrete violation"):
            dialog.Feasibility.model_validate(raw)
    data, _, rows, final = checked(REPLY, ISSUE, REPLY, OK)
    rows[1]["discarded"]["problem"] = "A different violation."
    with pytest.raises(ValueError, match="input mismatch"):
        validate_writing(rows, data, final)


def test_feasibility_reviews_do_not_depend_on_clock_keywords():
    data = study.context(study.cases()["private"])
    result = dialog.Decision.model_validate(REPLY)
    assert dialog.needs_check(data, result)
    assert not dialog.needs_check({**data, "intent": "source"}, result)
    assert not dialog.needs_check({**data, "scope": {"conflict": "Missing title"}}, result)


def test_project_observations_are_not_copied_into_discarded_receipts():
    data = study.context(study.cases()["market"])
    note = "The most recent replay ended before opening the menu."
    data["evidence"] = [
        {
            "key": "test-key",
            "statement": "A catalog description.",
            "project_notes": [{"text": note}],
        }
    ]
    model = Script({**REPLY, "answer": note}, ISSUE, REPLY, OK)
    receipts = []
    final = dialog.write_decision(model, receipts, data)
    assert final.answer == REPLY["answer"]
    assert note not in str(receipts) and note not in str(model.calls[1])
