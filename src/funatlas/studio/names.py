"""Load title aliases once per edition and match the longest name at each occurrence."""

import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass

from .catalog import Listing
from .sources import Game

WORD = re.compile("[a-z0-9]+")
INTRODUCTIONS = {
    "in",
    "from",
    "called",
    "titled",
    "about",
    "playing",
    "versus",
    "vs",
    "compare",
    "like",
    "unlike",
}
TITLE_PREFIX = {"called", "titled", "playing", "vs", "versus"}
TITLE_SUFFIX = {"patch", "reviews", "review", "players", "update"}
QUOTES = [('"', '"'), ("'", "'"), ("“", "”"), ("‘", "’")]


def normalize(text: str) -> str:
    return " ".join(WORD.findall(unicodedata.normalize("NFKC", text).casefold()))


@dataclass(frozen=True)
class Alias:
    app: int
    name: str
    display: str
    focus: bool
    field: bool

    def reference(self, previous: str, following: str, query: str, folded: str) -> bool:
        if not previous and not following:
            return True
        if self.focus and len(self.name) >= 4:
            return True
        for opening, closing in QUOTES:
            if f"{opening}{self.name}{closing}" in folded:
                return True
            if self.field and f"{opening}{self.display.casefold()}{closing}" in folded:
                return True
        if len(self.name) < 3:
            return False
        if self.field:
            if previous in TITLE_PREFIX or (previous == "in" and not following):
                return True
            # A sentence-initial verb such as "Roll" can also be a catalog title.
            if not previous and " " not in self.name and following not in TITLE_SUFFIX:
                return False
        elif previous in INTRODUCTIONS:
            return True
        return self.display != self.display.lower() and self.display in query


class Names:
    """Ordinary phrases like 'dead hand' can be titles. Allow exact AppIDs for disambiguation."""

    def __init__(self, catalog: dict[int, Listing], focus: dict[int, Game], *, broad: bool = False):
        self.terms: dict[str, list[Alias]] = defaultdict(list)
        self.longest = 0
        # Acquiring a first account must not turn an ordinary phrase into a title match.
        # Generated aliases are truncated labels, not independently curated synonyms.
        for app, g in catalog.items():
            aliases = {g.title}
            curated = app in focus and focus[app].key != f"g{app}"
            field = not curated and (broad or app in focus)
            if curated:
                aliases.update([focus[app].name, focus[app].alias])
            for display in sorted(aliases):
                term = normalize(display)
                if term:
                    self.terms[term].append(Alias(app, term, display, curated, field))
                    self.longest = max(self.longest, len(term.split()))

    def match(self, query: str) -> list[int]:
        tokens = normalize(query).split()
        folded = query.casefold()
        matches: set[int] = set()
        start = 0
        while start < len(tokens):
            previous = tokens[start - 1] if start > 0 else ""
            for end in range(min(len(tokens), start + self.longest), start, -1):
                name = " ".join(tokens[start:end])
                options = self.terms.get(name)
                if not options:
                    continue
                following = tokens[end] if end < len(tokens) else ""
                selected = [a for a in options if a.reference(previous, following, query, folded)]
                if selected:
                    matches.update(a.app for a in selected)
                    start = end
                    break
            else:
                start += 1
        return sorted(matches)
