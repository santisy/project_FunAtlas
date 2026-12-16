"""Keep a small, inspectable record of designer wording separate from model suggestions."""

import re
from collections.abc import Sequence
from typing import Literal, Self

from pydantic import Field, model_validator

from .sources import Record

FieldName = Literal["brief", "question", "observation"]


class DesignerLine(Record):
    turn: int = Field(gt=0, strict=True)
    field: FieldName
    text: str = Field(min_length=1, max_length=260)


class Contrast(Record):
    """Two explanations for a shared action should imply different follow-up observations."""

    assumption: str = Field(min_length=3, max_length=360)
    hold_fixed: str = Field(min_length=3, max_length=360)
    prediction: str = Field(min_length=3, max_length=360)
    rival_prediction: str = Field(min_length=3, max_length=360)

    @model_validator(mode="after")
    def distinct(self) -> Self:
        if self.prediction.strip().casefold() == self.rival_prediction.strip().casefold():
            raise ValueError("Predict a different result under the alternative explanation")
        return self


def _segments(text: str) -> list[str]:
    """Bound sentence metadata even for long lists. Every line is a literal substring."""
    parts = re.split(r"(?<=[.!?])\s+|\n+", text.strip())
    if len(parts) > 12:
        parts = [text]
    result = []
    for part in parts:
        while len(part) > 260:
            end = part.rfind(" ", 130, 261)
            end = 260 if end < 0 else end
            result.append(part[:end].strip())
            part = part[end:]
        result.append(part.strip())
    return [piece for piece in result if piece]


def designer_lines(
    previous: Sequence[DesignerLine], turn: int, brief: str, question: str, observation: str
) -> list[DesignerLine]:
    if any(line.turn >= turn for line in previous):
        raise ValueError("History contains an invalid turn number")
    current: list[tuple[FieldName, str]] = [
        ("brief", brief),
        ("question", question),
        ("observation", observation),
    ]
    # Ask the planner to select IDs. It cannot rephrase its own suggestions as the user's words.
    return [
        *previous,
        *[
            DesignerLine(turn=turn, field=field, text=part)
            for field, value in current
            for part in _segments(value)
        ],
    ]


def carry(lines: Sequence[DesignerLine], keep: Sequence[int]) -> list[DesignerLine]:
    """Newer lines take precedence when the studio repeats an unchanged brief."""
    selected = {i for i in keep if 0 <= i < len(lines)}
    fresh: dict[tuple[str, str], DesignerLine] = {}
    for i in sorted(selected):
        line = lines[i]
        fresh[(line.field, line.text)] = line
    return sorted(fresh.values(), key=lambda line: line.turn)[-6:]


NUMBER_WORDS = [
    "zero",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "eleven",
    "twelve",
    "thirteen",
    "fourteen",
    "fifteen",
    "sixteen",
    "seventeen",
    "eighteen",
    "nineteen",
    "twenty",
]


def mentions(values: Sequence[int], lines: Sequence[DesignerLine]) -> bool:
    """Reject absent values. This does not prove their mapping to card roles."""
    words = set(
        re.findall(
            r"\b\w+\b",
            " ".join(line.text.casefold() for line in lines if line.field != "observation"),
        )
    )
    return all(
        str(v) in words
        or (v < len(NUMBER_WORDS) and NUMBER_WORDS[v] in words)
        or (v == 0 and "free" in words)
        for v in values
    )
