"""Serving policies added after the registered dialogue comparison."""

from collections.abc import Sequence
from typing import Any

from pydantic import Field

from .design_context import DesignerLine, carry
from .design_dialogue import (
    PLAN,
    PLAN_REPAIR,
    Decision,
    ResearchPlan,
    planner_input,
    write_decision,
)
from .engine import Call, Phrase, Prior, Receipt, Request, generate
from .names import normalize
from .pack import Pack


class DirectPlan(ResearchPlan):
    """Search always begins with the original question. Rewrites are optional."""

    searches: list[Phrase] = Field(max_length=3)


def literal_titles(pack: Pack, titles: list[str], designer: str) -> list[str]:
    """Resolve a shortened label only when a single full title is already in the input."""
    if not titles:
        return []
    mentioned = [pack.catalog[a].title for a in pack.names.match(designer)]
    resolved = []
    for title in titles:
        term = normalize(title)
        if term in pack.names.terms or not term:
            resolved.append(title)
            continue
        candidates = [
            full for full in mentioned if full in designer and f" {term} " in f" {normalize(full)} "
        ]
        resolved.append(
            candidates[0] if len(candidates) == 1 and len(candidates[0]) <= 140 else title
        )
    return resolved


def plan_request(
    call: Call,
    receipts: list[Receipt],
    request: Request,
    history: Sequence[Prior],
    pack: Pack,
    *,
    instruction: str = PLAN,
) -> tuple[ResearchPlan, list[DesignerLine]]:
    data, lines = planner_input(request, history, pack)
    plan = generate(
        call, receipts, "understand", instruction, data, DirectPlan, 650, retry_extra=PLAN_REPAIR
    )
    retained = carry(lines, plan.keep)
    if plan.titles and not request.app:
        text = " ".join([request.brief, request.question, request.observation])
        if plan.coverage.relation == "continue":
            text = " ".join([*(line.text for line in retained if line.turn < data["turn"]), text])
        plan = plan.model_copy(update={"titles": literal_titles(pack, plan.titles, text)})
    return plan, retained


def empty_source(context: dict[str, Any]) -> Decision:
    """Describe only the verified absence in this edition and scope."""
    scope = context["scope"]
    if scope.get("conflict"):
        reason = "The selected game and genre or the requested comparison are incompatible."
        question = "Which game or genre should I keep as the reference?"
    elif scope.get("unresolved"):
        reason = "I could not identify the requested reference game unambiguously."
        question = "What is its Steam AppID or exact catalog title?"
    elif scope.get("catalog_only"):
        reason = "I found a catalog listing without a searchable observation in this edition."
        question = "May I search other games that use the same interaction?"
    else:
        reason = "No record reached the answer under the current game and source filters."
        question = "Which source or in-game observation could we check next?"
    return Decision(
        status="insufficient",
        answer=reason
        + " I cannot verify the requested claim or estimate a player rate from this search.",
        revision="The new message provides no independent source in this collection."
        if context["turn"] > 1
        else None,
        question=question,
    )


def respond(call: Call, receipts: list[Receipt], context: dict[str, Any]) -> Decision:
    start = len(receipts)
    try:
        return write_decision(call, receipts, context)
    except RuntimeError:
        # Only two structurally rejected answers with an empty source window qualify.
        if (
            context["intent"] == "source"
            and not context["evidence"]
            and [r.stage for r in receipts[start:]] == ["answer", "answer"]
        ):
            return empty_source(context)
        raise
