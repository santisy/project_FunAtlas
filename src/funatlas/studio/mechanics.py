"""A small versioned search vocabulary. Labels affect recall, never the quoted evidence."""

import re
from functools import lru_cache

from .records import Transition

# Match observable model-independent relationships rather than particular titles or source keys.
FACETS = {
    "opening hand": r"\b(?:open(?:ing)?|initial|first|start\w*)\b.{0,36}\b(?:hands?|draws?|cards? order)\b|\bhand\b.{0,22}\b(?:start\w*|opening)\b",
    "guarantee": r"\b(?:always|guarantee\w*|guaranteed|certain|fixed|every copy|assur\w+)\b",
    "refund": r"\b(?:refund\w*|return(?:ed|s)?|restor\w*|pay back|reimburs\w+)\b",
    "resource energy": r"\b(?:energy|mana|stamina|ember|action points?)\b",
    "ingredient recipe": r"\b(?:ingredients?|recipes?|cook\w*|dishes|dish|meals?|food|kitchen|sush[i]|ramen|noodles?|bowls?|omelets?)\b",
    "waiting customer": r"\b(?:customers?|guests?|diners?|patience|wait\w*|serving|queued? orders?)\b",
    "commitment": r"\b(?:commit\w*|undo|cancel\w*|revers\w*|lock\w*|irreversible|back out)\b",
    "reward skip": r"\b(?:skip\w*|declin\w*|pass up|forgo\w*|reject\w*)\b",
    "shop reroll": r"\b(?:reroll\w*|re-roll\w*|refresh\w*|restock\w*)\b",
    "score threshold": r"\b(?:score\w*|scoring|threshold\w*|multipli\w*|points?|rounding)\b",
    "effect ordering": r"\b(?:order of|sequenc\w*|priority|resolution order|trigger\w*|resolv\w*|activat\w+)\b",
    "visible feedback": r"\b(?:telegraph\w*|visible|readab\w*|preview\w*|display\w*|warning\w*|indicator\w*|tooltip\w*|feedback|inspec\w*|reveal\w*)\b",
    "position": r"\b(?:adjacen\w*|nearby|touching|position\w*|placement|slots?|grid)\b",
    "variety": r"\b(?:variety|repeat\w*|repetiti\w*|diversity|same|replay\w*|stale|boring)\b",
}

# The expressions use lowercase ASCII literals and no captures. Their union
# locates the earliest possible hit, but a single match can hide other labels.
_FIRST = re.compile("|".join(FACETS.values()), re.ASCII)
_PATTERNS = {key: re.compile(pattern, re.ASCII) for key, pattern in FACETS.items()}


@lru_cache(maxsize=8192)
def facets(text: str) -> frozenset[str]:
    if not isinstance(text, str) or not text.isascii():
        # Unicode word boundaries and IGNORECASE cannot be reproduced by lower().
        return frozenset(k for k, p in FACETS.items() if re.search(p, text, re.I))
    lowered = text.lower()
    first = _FIRST.search(lowered)
    if first is None:
        return frozenset()
    # Search independently from this offset to retain overlapping matches.
    start = first.start()
    return frozenset(k for k, p in _PATTERNS.items() if p.search(lowered, start))


def vocabulary(statement: str, change: Transition | None) -> str:
    labels = set(facets(statement))
    if change:
        labels.update([change.phase, change.operator])
    return " ".join(sorted(labels))


def affinity(question: str, statement: str, change: Transition | None) -> float:
    requested = facets(question)
    if not requested:
        return 0.0
    actual = facets(statement)
    if change:
        actual = actual | {change.operator}
    return len(requested & actual) / len(requested)
