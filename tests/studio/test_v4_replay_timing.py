"""Only an approved, offered and proven recovery can constrain the writer."""

import json
from datetime import UTC, datetime

import pytest

from funatlas.flash import MODEL, Completion, Usage, request_digest
from funatlas.studio import replay_timing as audit
from funatlas.studio.billing import FINGERPRINT
from funatlas.studio.design_dialogue import Decision
from funatlas.studio.replay_limits import Reading, RecoveryNote, Window, available, violation
from funatlas.studio.revision_types import ReviewNote, ReviewState

WINDOW = Window(receipt="recover", evidence="link", latest_move=3)
OBSERVED = "Tested another click on the third choice."
NOTE = RecoveryNote(id="recover", text=OBSERVED, share_with_model=True, latest_move=3)
ROW = dict(
    key="link",
    statement="Unrelated source text must not travel to the timing reader.",
    project_notes=[{"id": NOTE.id, "text": NOTE.text}],
)
CONTEXT = dict(
    game="Five choices. Choose a tile each time.",
    playtest="",
    previous_suggestion="Preview the last move.",
    ask="Can the preview still save this loss?",
    intent="design",
    scope={},
    turn=2,
    evidence=[ROW],
)
DRAFT = Decision(status="explanation", answer="The final choice can save it.", revision="Keep it.")


def read(**extra):
    return Reading.model_validate(
        dict(
            goal="save_run",
            claim="can_save",
            before_move=5,
            receipt="recover",
            contradicts_replay=False,
        )
        | extra
    )


def calls(*answers):
    queue = iter(answers)

    def call(stage, body):
        assert stage == "replay_timing"
        assert ROW["statement"] not in str(body)
        assert OBSERVED in str(body)
        response = next(queue)
        return Completion(
            requested_at=datetime.now(UTC),
            input_sha256=request_digest(body),
            model=MODEL,
            fingerprint=FINGERPRINT,
            finish="stop",
            ms=1,
            usage=Usage(prompt_tokens=12, completion_tokens=5),
            content=response.model_dump_json() if response else "invalid",
        )

    return call


def test_no_free_text_promotion_and_no_private_or_omitted_receipt():
    raw = ReviewNote.model_validate(NOTE.model_dump(exclude={"latest_move"}))
    assert not available(ReviewState(notes={"link": [raw]}), [ROW])
    snapshot = ReviewState(notes={"link": [NOTE]}).model_copy(deep=True)
    assert available(snapshot, [ROW]) == [WINDOW]
    assert not available(snapshot, [])
    assert not available(snapshot, [dict(ROW, project_notes=[{"id": NOTE.id, "text": "fake"}])])
    assert not available(snapshot.model_copy(update={"excluded": ["link"]}), [ROW])
    hidden = NOTE.model_copy(update={"share_with_model": False})
    assert not available(ReviewState(notes={"link": [hidden]}), [ROW])
    older = ReviewState(notes={"link": [NOTE, raw, raw]})
    assert not available(older, [ROW])
    assert "latest_move" not in json.dumps(snapshot.model_dump())
    assert audit.assess(calls(), [], CONTEXT, DRAFT, []) == (DRAFT, None)


@pytest.mark.parametrize(
    ("edit", "expected"),
    [
        (dict(before_move=3), None),
        (dict(before_move=4), "too_late"),
        (dict(before_move=None), "unlocated"),
        (dict(receipt="other"), "unknown_path"),
        (dict(before_move=2, contradicts_replay=True), "conflicting"),
        (dict(goal="explain", claim="explanation_only"), None),
        (dict(claim="explanation_only"), "off_goal"),
        (dict(claim="too_late", before_move=None), None),
        (dict(claim="too_late", receipt=None), "unknown_path"),
    ],
)
def test_each_path_has_its_own_window(edit, expected):
    earlier = Window(receipt="different", evidence="second", latest_move=1)
    assert violation([earlier, WINDOW], read(**edit)) == expected


def test_one_correction_rechecked_unchanged_inputs_and_no_goal_switch(monkeypatch):
    attempts = []
    replacement = DRAFT.model_copy(update={"answer": "Preview before move 3."})

    def repair(call, receipts, data):
        assert "move 3" in data["rejected_condition"]
        attempts.append(data)
        return replacement

    monkeypatch.setattr(audit, "write_decision", repair)
    records = []
    result, stamp = audit.assess(
        calls(read(), read(before_move=3)), records, CONTEXT, DRAFT, [WINDOW]
    )
    assert result == replacement
    assert stamp and stamp.disposition == "repaired" and stamp.issues == ["too_late"]
    assert len(records) == 2 and len(attempts) == 1
    assert "rejected_condition" not in CONTEXT
    changed = read(goal="explain", claim="explanation_only", before_move=None)
    result, stamp = audit.assess(calls(read(), changed), [], CONTEXT, DRAFT, [WINDOW])
    assert result.status == "clarify" and "move 3" in result.answer
    assert stamp and stamp.issues == ["too_late", "conflicting"]
    assert len(attempts) == 2


def test_unverifiable_draft_is_withheld_without_concealing_budget_errors():
    got, stamp = audit.assess(calls(None, None), [], CONTEXT, DRAFT, [WINDOW])
    assert stamp and stamp.disposition == "withheld" and stamp.issues == ["unchecked"]
    assert got.status == "clarify" and got.question and "move 3" in got.answer
    huge = dict(CONTEXT, game="x" * 12001)
    assert audit.assess(calls(), [], huge, DRAFT, [WINDOW])[0].status == "clarify"

    def blocked(*args):
        raise RuntimeError("Meter full")

    with pytest.raises(RuntimeError, match="Meter full"):
        audit.assess(blocked, [], CONTEXT, DRAFT, [WINDOW])


def test_first_turn_has_no_synthetic_previous_answer_or_revision():
    fresh = DRAFT.model_copy(update={"answer": "Explain the loss.", "revision": None})
    context = dict(CONTEXT, turn=1, previous_suggestion="")
    data = audit.reader_input(context, [WINDOW], fresh)
    assert data["previous"] == "" and "revision" not in data["draft"]
    reading = read(goal="explain", claim="explanation_only", before_move=5)
    answer, checked = audit.assess(calls(reading), [], context, fresh, [WINDOW])
    assert fresh == answer and checked and checked.disposition == "accepted"
