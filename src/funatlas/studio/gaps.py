"""Explain the exact constraint on an empty search without inventing a fact."""

from typing import Any

from .design_dialogue import Decision
from .pack import Pack

SOURCES = {
    "review": "Steam reviews",
    "discussion": "forum posts",
    "announcement": "developer announcements",
    "wiki": "Wikipedia gameplay rules",
    "store": "store descriptions",
}


def missing(pack: Pack, context: dict[str, Any]) -> Decision:
    scope = context["scope"]
    unknown = [str(i) for i in scope["apps"] if i not in pack.catalog]
    games = [pack.catalog[i].title for i in scope["apps"] if i in pack.catalog]
    if scope.get("conflict"):
        answer = scope["conflict"]
        question = "Which game or genre should I use for this comparison?"
    elif unknown:
        answer = f"This edition has no catalog entry for Steam AppID {', '.join(unknown)}."
        question = "Can you check the AppID or share an observation from your own build?"
    elif scope.get("unresolved"):
        names = ", ".join(scope["unresolved"])
        answer = f"I could not match “{names}” to a unique game in this catalog."
        question = "Which game does it refer to? A Steam AppID also works."
    elif scope.get("catalog_only"):
        names = ", ".join(scope["catalog_only"])
        answer = f"The catalog lists {names}, but this edition has no design observations for it."
        question = "What interaction should I look for in other games?"
    else:
        sources = " or ".join(SOURCES[c] for c in scope["channels"]) or "design records"
        where = " for " + ", ".join(games) if games else ""
        answer = f"The current search returned no {sources}{where}."
        question = (
            "Which other type of source would be useful?"
            if scope["channels"]
            else "Which action or specific game should I check?"
        )
    return Decision(
        status="insufficient",
        answer=answer + " I cannot verify the claim from this selection.",
        revision="I still need a source for the requested claim." if context["turn"] > 1 else None,
        question=question,
    )
