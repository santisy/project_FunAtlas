"""Check the timing of a suggestion without inventing a replacement game rule."""

from typing import Any

from .design_dialogue import Decision
from .engine import RETRY, Call, Receipt, RecoveryProof, ReplayCheck, encode, generate
from .replay_limits import Issue, Reading, Window, available, violation
from .replay_timing import CHECK, reader_input
from .revision_types import ReviewState


def screen(
    call: Call,
    receipts: list[Receipt],
    context: dict[str, Any],
    draft: Decision,
    windows: list[Window],
) -> Issue | None:
    """The reader extracts the claim. Move numbers and provenance stay server-owned."""
    data = reader_input(context, windows, draft)
    if len(CHECK + RETRY + encode(data)) > 12000:
        return "unchecked"
    start = len(receipts)
    try:
        reading = generate(call, receipts, "replay_timing", CHECK, data, Reading, 185)
    except RuntimeError:
        # A provider failure is not a format rejection and must not be relabeled.
        if len(receipts) - start != 2:
            raise
        return "unchecked"
    return violation(windows, reading)


def limit_to_proof(windows: list[Window], follow_up: bool) -> Decision:
    """A second free-form draft can invent actions even if its move number is correct."""
    if len(windows) > 1:
        answer = (
            "The shared replays have separate last chances to win. "
            "I could not tie the proposed change to one verified path."
        )
        question = "Which of the listed replay receipts should we examine?"
    else:
        move = windows[0].latest_move
        answer = (
            f"On this run, a different choice at move {move} could still lead to a win. "
            f"Every continuation after the recorded choice at move {move} lost. "
            f"To preserve a chance of winning under the same rules, offer help before "
            f"the player commits to move {move} or earlier. A later explanation could still "
            "help on another attempt. The replay cannot establish what a player would prefer."
        )
        question = f"What information may we show before the choice at move {move}?"
    return Decision(
        status="clarify",
        answer=answer,
        revision="I could not verify the proposed change against this replay."
        if follow_up
        else None,
        question=question,
    )


def check(
    call: Call,
    receipts: list[Receipt],
    context: dict[str, Any],
    draft: Decision,
    reviews: ReviewState,
) -> tuple[Decision, ReplayCheck | None]:
    windows = available(reviews, context["evidence"])
    if not windows:
        return draft, None
    paths = [
        RecoveryProof(
            **window.model_dump(),
            observation=next(
                note.text for note in reviews.shared(window.evidence) if note.id == window.receipt
            ),
        )
        for window in windows
    ]
    issue = screen(call, receipts, context, draft, windows)
    result = limit_to_proof(windows, context["turn"] > 1) if issue else draft
    return result, ReplayCheck(paths=paths, issue=issue)
