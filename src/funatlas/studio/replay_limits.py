"""Keep a verified recovery bound attached to the observation that grants its use."""

from typing import Annotated, Any, Literal, Self

from pydantic import Field, model_validator

from .revision_types import ReviewNote, ReviewState
from .sources import Key, Record

Move = Annotated[int, Field(strict=True, ge=1, le=160)]


class RecoveryNote(ReviewNote):
    """Created only by the project reader after joining a trusted browser recovery."""

    latest_move: Move


class Window(Record):
    """Switching away from the observed path can still win at this one-based move."""

    evidence: Key
    receipt: Key
    latest_move: Move


def available(reviews: ReviewState, rows: list[dict[str, Any]]) -> list[Window]:
    """Enforce both local consent and this writer's actual evidence window."""
    windows = []
    for row in rows:
        key = row["key"]
        for note in reviews.shared(key):
            if isinstance(note, RecoveryNote) and {
                "id": note.id,
                "text": note.text,
            } in row.get("project_notes", []):
                windows.append(Window(evidence=key, receipt=note.id, latest_move=note.latest_move))
    return windows


class Reading(Record):
    """The reader identifies the claim. Only code compares the move to the bound."""

    goal: Literal["save_run", "explain", "other", "unclear"]
    claim: Literal["can_save", "too_late", "explanation_only", "unrelated", "unclear"]
    receipt: Key | None
    before_move: Move | None
    contradicts_replay: bool = Field(strict=True)


Issue = Literal["unchecked", "conflicting", "unknown_path", "too_late", "unlocated", "off_goal"]


class TimingAudit(Record):
    windows: list[Window] = Field(min_length=1)
    disposition: Literal["accepted", "repaired", "withheld"]
    issues: list[Issue] = Field(max_length=2)
    readings: list[Reading] = Field(max_length=2)

    @model_validator(mode="after")
    def consistent(self) -> Self:
        expected = {"accepted": 0, "repaired": 1}
        if self.disposition in expected:
            repairs = expected[self.disposition]
            if len(self.issues) != repairs or len(self.readings) != repairs + 1:
                raise ValueError("Missing timing audit")
        elif not self.issues:
            raise ValueError("Withholding requires a reason")
        return self


def violation(windows: list[Window], reading: Reading) -> Issue | None:
    if reading.contradicts_replay:
        return "conflicting"
    if reading.claim == "can_save":
        window = next((w for w in windows if w.receipt == reading.receipt), None)
        if not window:
            return "unknown_path"
        if reading.before_move is None:
            return "unlocated"
        if reading.before_move > window.latest_move:
            return "too_late"
    elif reading.goal == "save_run":
        if reading.claim != "too_late":
            return "off_goal"
        if not any(w.receipt == reading.receipt for w in windows):
            return "unknown_path"
    elif reading.claim == "unclear" or reading.goal == "unclear":
        return "unchecked"
    return None
