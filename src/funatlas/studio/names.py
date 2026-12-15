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


def normalize(text: str) -> str:
    return " ".join(WORD.findall(unicodedata.normalize("NFKC", text).casefold()))


@dataclass(frozen=True)
class Alias:
    app: int
    name: str
    display: str
    focus: bool


class Names:
    """Ordinary phrases like 'dead hand' can be titles. Allow exact AppIDs for disambiguation."""

    def __init__(self, catalog: dict[int, Listing], focus: dict[int, Game]):
        self.terms: dict[str, list[Alias]] = defaultdict(list)
        self.longest = 0
        for app, g in catalog.items():
            aliases = {g.title}
            if app in focus:
                aliases.update([focus[app].name, focus[app].alias])
            for display in sorted(aliases):
                term = normalize(display)
                if term:
                    self.terms[term].append(Alias(app, term, display, app in focus))
                    self.longest = max(self.longest, len(term.split()))

    def match(self, query: str) -> list[int]:
        tokens = normalize(query).split()
        matches: set[int] = set()
        start = 0
        while start < len(tokens):
            introduced = start > 0 and tokens[start - 1] in INTRODUCTIONS
            for end in range(min(len(tokens), start + self.longest), start, -1):
                name = " ".join(tokens[start:end])
                options = self.terms.get(name)
                if not options:
                    continue
                selected = [
                    a
                    for a in options
                    if (start == 0 and end == len(tokens))
                    or (len(name) >= 3 and introduced)
                    or (a.focus and len(name) >= 4)
                    or (len(name) >= 3 and a.display in query and a.display != a.display.lower())
                    or any(f"{q}{name}{q}" in query.casefold() for q in ("'", '"'))
                ]
                if selected:
                    matches.update(a.app for a in selected)
                    start = end
                    break
            else:
                start += 1
        return sorted(matches)
