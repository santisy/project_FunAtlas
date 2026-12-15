"""Evidence eligibility, distinct from name and store-tag discovery."""

from datetime import datetime
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, model_validator

from ..config import PACKAGE
from ..steam import AppId
from .sources import Digest, Key, Record

BUNDLE = PACKAGE / "data/studio"
CARDS = frozenset({1666, 791774, 9271, 13070, 6835})


class Topic(Record):
    id: Key
    en: str
    terms: list[str] = Field(min_length=1)
    scan: str


class Listing(Record):
    app: AppId
    status: Literal["released", "unreleased", "unconfirmed", "unavailable", "other"]
    title: str = ""
    release: int | None = None
    early: bool = False
    tags: list[int] = Field(default_factory=list)
    reviews: int | None = Field(default=None, ge=0)
    nbytes: int = Field(default=0, ge=0)
    sha256: Digest | None = None
    cues: dict[Key, tuple[int, int]] = Field(default_factory=dict)

    @model_validator(mode="after")
    def check(self) -> Self:
        if self.status == "released" and not (self.title and self.sha256 and self.release):
            raise ValueError("Missing catalog identity")
        if self.status != "released" and self.cues:
            raise ValueError("Unreleased entries cannot seed evidence")
        if any(not 0 <= start < end <= self.nbytes for start, end in self.cues.values()):
            raise ValueError("Cue outside normalized listing")
        return self

    @property
    def cross_tag(self) -> bool:
        return bool(CARDS.intersection(self.tags))

    @property
    def band(self) -> int:
        return sum((self.reviews or 0) >= n for n in (25, 250, 2500))

    @property
    def link(self) -> str:
        return f"https://store.steampowered.com/app/{self.app}/?l=english"


class Page(Record):
    fetched: datetime
    rows: list[Listing] = Field(min_length=1, max_length=35)


def listings(
    root: Path = BUNDLE, *, fetched: dict[int, datetime] | None = None
) -> dict[int, Listing]:
    result = {}
    with (root / "catalog.jsonl").open("rb") as stream:
        for line in stream:
            page = Page.model_validate_json(line)
            if page.fetched.tzinfo is None:
                raise ValueError("Catalog needs retrieval timezone")
            for entry in page.rows:
                if fetched is not None:
                    fetched[entry.app] = page.fetched
                if entry.app in result:
                    raise ValueError("Duplicate catalog application")
                if entry.status == "released" and (entry.release or 0) > page.fetched.timestamp():
                    raise ValueError("Release is in the future")
                result[entry.app] = entry
    return result
