"""Resolve ambiguous one-word titles in the v0.5 catalog while preserving older editions."""

import re

from .catalog import Listing
from .names import QUOTES, Alias, Names
from .sources import Game

_PREPOSITIONS = frozenset(
    [
        "against",
        "after",
        "as",
        "at",
        "before",
        "between",
        "by",
        "during",
        "for",
        "from",
        "in",
        "into",
        "near",
        "on",
        "over",
        "through",
        "to",
        "under",
        "until",
        "versus",
        "via",
        "with",
        "without",
    ]
)


class _Preposition(Alias):
    """In 'playing against a timer', 'against' describes the action."""

    def reference(self, previous: str, following: str, query: str, folded: str) -> bool:
        if (
            previous != "playing"
            or not following
            or len(self.name) < 3
            or (self.focus and len(self.name) >= 4)
        ):
            return super().reference(previous, following, query, folded)
        if any(
            f"{left}{self.name}{right}" in folded
            or (self.field and f"{left}{self.display.casefold()}{right}" in folded)
            for left, right in QUOTES
        ):
            return True
        # A deliberate title spelling can disambiguate a word in running text.
        return self.display != self.display.lower() and bool(
            re.search(r"(?<!\w)" + re.escape(self.display) + r"(?!\w)", query)
        )


class SnapshotNames(Names):
    def __init__(
        self, catalog: dict[int, Listing], focus: dict[int, Game], *, broad: bool = False
    ) -> None:
        super().__init__(catalog, focus, broad=broad)
        for name in self.terms.keys() & _PREPOSITIONS:
            self.terms[name] = [
                _Preposition(a.app, a.name, a.display, a.focus, a.field) for a in self.terms[name]
            ]
