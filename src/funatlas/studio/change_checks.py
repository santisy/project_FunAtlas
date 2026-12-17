"""Evaluate declared arithmetic and simple literal-copy constraints before publication."""

import re
from typing import Annotated, Any

from pydantic import Field, StringConstraints

from .arithmetic import show
from .choice_table import Formula, expand
from .sources import Record

Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=320)]
_LIMIT = re.compile(
    r"\b(?:(under|fewer than|less than|at most|up to|no more than|maximum of|exactly|at least|minimum of|over|more than) +)?"
    r"(\d{1,5})[ -]+(characters?|chars?|words?)\b",
    re.I,
)
_PREFIX = re.compile(
    r"""\b(?:start|begin)(?:s|ning|ing)?(?: with)?\s+['"‘“]([^'"’”\n]{1,120})['"’”]""", re.I
)


def _requirements(data: dict[str, Any]) -> list[str]:
    return [
        data["game"],
        *(r["text"] for r in data["prior"] if r["field"] == "question"),
        data["ask"],
    ]


def count_copy(text: str, rules: list[str]) -> str:
    """Respect explicit English lengths. A later restriction on the same unit takes priority."""
    if not text.isprintable() or text != text.strip():
        raise ValueError("Use a visible single-line replacement")
    sizes = {"character": len(text), "word": len(text.split())}
    limits: dict[str, tuple[int, int | None]] = {}
    prefix = ""
    for rule in rules:
        for match in _LIMIT.finditer(rule):
            op, amount, unit = match.groups()
            unit = "word" if unit.lower().startswith("word") else "character"
            sign = (op or "").lower()
            exact = sign == "exactly"
            new = int(amount)
            if sign in ("at least", "minimum of", "over", "more than"):
                limits[unit] = (new + int(sign in ("over", "more than")), None)
            else:
                limits[unit] = (
                    new if exact else 0,
                    new - int(sign in ("under", "fewer than", "less than")),
                )
        for match in _PREFIX.finditer(rule):
            prefix = match[1]
    if prefix and not text.startswith(prefix):
        raise ValueError("Replacement text lacks the required opening")
    for unit, (low, high) in limits.items():
        if sizes[unit] < low or (high is not None and sizes[unit] > high):
            raise ValueError(
                f"Replacement has {sizes[unit]} {unit}s and violates the length requirement"
            )
    return f"{len(text)} characters and {sizes['word']} words"


class Edit(Record):
    """A proposed rule delta, with separate support for strings and comparisons."""

    permission: Text
    lever: Short
    before: Short
    after: Short
    literal: bool = Field(strict=True)
    witness: str = Field(min_length=5, max_length=550)
    checks: list[Formula] = Field(max_length=5)

    def validate_change(self, data: dict[str, Any]) -> list[str]:
        rules = _requirements(data)
        if not any(self.permission in source for source in rules):
            raise ValueError("Quote one exact rule supplied by the maker")
        if self.before.casefold().rstrip(".") == self.after.casefold().rstrip("."):
            raise ValueError("Use a different setting from the live baseline")
        if self.literal:
            count_copy(self.after, rules)
        return [show(expand(test)) for test in self.checks]

    def preflight(self, data: dict[str, Any]) -> list[str]:
        """Bounded facts for a repair. No generated proof text becomes a constraint."""
        try:
            return self.validate_change(data)
        except ValueError as exc:
            return ["Fix the draft. " + str(exc)[:160]]

    def change(self, data: dict[str, Any]) -> str:
        if self.literal:
            count = count_copy(self.after, _requirements(data))
            return f"For {self.lever}, replace “{self.before}” with “{self.after}” ({count})."
        return f"Change {self.lever} from {self.before} to {self.after.rstrip('.')}."
