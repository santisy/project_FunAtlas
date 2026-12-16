"""Compare two choices in the same decision state under two game settings."""

import math
import re
from fractions import Fraction
from typing import Annotated, Any, Literal

from pydantic import Field, StringConstraints

from . import arithmetic
from .sources import Record

Formula = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=110)]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=96)]


def expand(formula: str) -> str:
    """Support a small exact binomial coefficient for draws without replacement."""

    def choose(match: re.Match[str]) -> str:
        n, k = map(int, match.groups())
        if not 0 <= k <= n <= 32:
            raise ValueError("Expected choose(n,k) with 0 <= k <= n <= 32")
        return "(" + str(math.comb(n, k)) + ")"

    if not 1 <= len(formula) <= 110:
        raise ValueError("Expected a short arithmetic formula")
    return re.sub(r"\bchoose\( *([0-9]{1,2}) *, *([0-9]{1,2}) *\)", choose, formula)


def value(formula: str) -> Fraction:
    """Reuse the bounded comparison parser, requiring a scalar expression."""
    text = expand(formula)
    if any(char in text for char in "=<>!"):
        raise ValueError("Use a scalar for one decision cell")
    _, values = arithmetic._parse(f"({text})==0")
    return values[0]


class Row(Record):
    """Values for the named objective, ordered by setting and option."""

    quantity: Label
    prefer: Literal["higher", "lower"]
    baseline: tuple[Formula, Formula]
    treatment: tuple[Formula, Formula]

    def compare(self) -> dict[str, str]:
        """Return optima and the shift in the relative return to the first option."""
        sign = 1 if self.prefer == "higher" else -1
        before = [value(x) for x in self.baseline]
        after = [value(x) for x in self.treatment]
        a, b = [sign * (pair[0] - pair[1]) for pair in (before, after)]

        def preferred(margin: Fraction) -> str:
            return "first" if margin > 0 else "second" if margin < 0 else "tie"

        return {
            "quantity": self.quantity,
            "prefer": self.prefer,
            "baseline_values": " vs ".join(map(str, before)),
            "treatment_values": " vs ".join(map(str, after)),
            "baseline_best": preferred(a),
            "treatment_best": preferred(b),
            "relative_gain_first": str(b - a),
        }


class Table(Record):
    first: Label
    second: Label
    rows: list[Row] = Field(max_length=3)
    checks: list[Formula] = Field(max_length=14)

    def compute(self) -> dict[str, Any]:
        if self.first.casefold() == self.second.casefold():
            raise ValueError("Expected two distinct choices available under both settings")
        if len({r.quantity.casefold() for r in self.rows}) != len(self.rows):
            raise ValueError("Expected distinct measures")
        result = [row.compare() for row in self.rows]
        checks = []
        for comparison in self.checks:
            text = expand(comparison)
            if not arithmetic.evaluate(text):
                raise ValueError("False arithmetic constraint " + comparison)
            checks.append(arithmetic.show(text))
        return {"first": self.first, "second": self.second, "outcomes": result, "checks": checks}

    def summary(self) -> str:
        computed = self.compute()
        if not self.rows and not self.checks:
            return ""
        lines = []
        if self.rows:
            lines.append(
                f"Computed for {self.first} versus {self.second}, before and after the change."
            )
            for row in computed["outcomes"]:
                lines.append(
                    f"{row['quantity']} ({row['prefer']} is better) "
                    f"{row['baseline_values']} → {row['treatment_values']}."
                )
        if self.checks:
            lines.append("The stated constraints give " + ", ".join(computed["checks"]) + ".")
        return " ".join(lines)
