"""Publish both judgments of a pairing without rewriting its original decision."""

from dataclasses import replace
from functools import cache
from hashlib import sha256
from typing import Literal

from pydantic import TypeAdapter

from .fieldwork import FIELD
from .pack import Pack
from .perspectives import ViewPage, ViewQuery, compare_views
from .sources import Key, Record

CHECKSUM = "23c6a82b9e4776420bc2bab125a2ba3b073eecf2e3711bf4d801479b63ee8008"


class ViewFilter(ViewQuery):
    assessment: Literal["agreed", "disputed"] | None = None


class Assessment(Record):
    positive: Key
    negative: Key
    id: Key
    editorial: Literal["trade-off", "different-perception"]
    masked_pass: bool
    reason: str
    rationale: str


class AssessedPage(ViewPage):
    assessments: list[Assessment]


@cache
def assessments() -> dict[tuple[str, str], Assessment]:
    body = (FIELD / "view-assessments.json").read_bytes()
    if sha256(body).hexdigest() != CHECKSUM:
        raise ValueError("Changed comparison assessments")
    entries = TypeAdapter(list[Assessment]).validate_json(body)
    return {(a.positive, a.negative): a for a in entries}


def assessed_views(
    pack: Pack, edition: str, filters: ViewFilter, *, excluded: tuple[str, ...] = ()
) -> AssessedPage:
    index = assessments()
    if filters.assessment:
        selected = tuple(
            view
            for view in pack.views
            if (check := index.get((view.positive, view.negative)))
            and check.masked_pass == (filters.assessment == "agreed")
        )
        pack = replace(pack, views=selected)
    page = compare_views(pack, edition, filters, excluded=excluded)
    readings = [
        entry
        for pair in page.comparisons
        if (entry := index.get((pair.positive.key, pair.negative.key)))
    ]
    return AssessedPage(
        **page.model_dump(exclude={"scope"}),
        assessments=readings,
        scope=(
            "Each candidate joins two accounts from one game. Read the second AI assessment "
            "by matching the two keys. When masked_pass is false, the accounts may concern "
            "different decisions or conditions. An absent assessment means unreviewed. "
            "A pairing cannot establish frequency, cause, a common build or player preference."
        ),
    )
