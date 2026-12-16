"""Retain a maker's own brief and last correction within one private MCP conversation."""

from collections.abc import Sequence
from typing import Any

from pydantic import Field

from .design_context import designer_lines
from .engine import Advice, Prior, Request


class MakerTurn(Prior):
    """The extra field stays in server memory. It is never taken from model output."""

    brief: str = Field(max_length=1600, exclude=True)


def remember(request: Request, result: Advice) -> MakerTurn:
    fields = result.prior(request.question).model_dump()
    return MakerTurn(**fields, brief=request.brief)


def restore(context: dict[str, Any], request: Request, history: Sequence[Prior]) -> None:
    """Prepare a design writer after retrieval, without changing source selection or planning."""
    if not history or context["intent"] not in {"design", "rules"}:
        return
    brief = next((t.brief for t in reversed(history) if isinstance(t, MakerTurn) and t.brief), "")
    if not request.brief and brief:
        context["game"] = brief
    if context["game"]:
        # An explicit replacement supersedes all excerpts from earlier briefs.
        context["prior"] = [p for p in context["prior"] if p["field"] != "brief"]
    last = history[-1]
    if request.brief and brief and request.brief != brief:
        return
    # The last correction is higher priority than fragments chosen from old playtest notes.
    turn = len(history)
    chosen = [p for p in context["prior"] if p["turn"] != turn or p["field"] != "question"]
    latest = designer_lines([], turn, "", last.question, "")
    context["prior"] = (chosen + [line.model_dump() for line in latest])[-6:]
