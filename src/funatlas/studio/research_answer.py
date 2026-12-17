"""Separate observations from a bounded recommendation, challenge or test."""

import json
from collections.abc import Sequence
from typing import Annotated, Any, Literal

from pydantic import Field, StringConstraints

from .evidence_reader import WINDOW, Number
from .evidence_search import independent
from .pack import Pack
from .reader import no_duplicates
from .sources import Record

Mode = Literal["account", "design", "contrast"]
Sentence = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=560, pattern=r"^[^\x00-\x1f\x7f]+$"
    ),
]


class Intent(Record):
    mode: Mode


class Finding(Record):
    cite: list[Number] = Field(max_length=2)
    missing: Sentence | None
    hypothesis: Sentence | None
    test: Sentence | None


def data(text: str) -> dict[str, Any]:
    obj = json.loads(text, object_pairs_hook=no_duplicates)
    if not isinstance(obj, dict):
        raise ValueError("Expected a JSON object")
    # Some Flash completions echo the response-format tag as a top-level constant.
    if obj.get("type") == "json_object":
        del obj["type"]
    return obj


def read(pack: Pack, mode: Mode, offered: Sequence[str], text: str) -> tuple[Finding, list[str]]:
    f = Finding.model_validate(data(text))
    if len(offered) > WINDOW or any(i > len(offered) for i in f.cite):
        raise ValueError("Unknown evidence row")
    keys = [offered[i - 1] for i in f.cite]
    if keys != independent(pack, keys) or (mode == "account" and len(keys) > 1):
        raise ValueError("Source count changed")
    if not keys:
        return Finding(
            cite=[],
            missing="No supporting observation was selected in this search.",
            hypothesis=None,
            test=None,
        ), []
    if mode == "account":
        f = f.model_copy(update={"hypothesis": None, "test": None})
    elif len(keys) < 2 and not f.missing:
        f = f.model_copy(update={"missing": "A second relevant, independent account is missing."})
    return f, keys
