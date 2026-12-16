"""A reported experience, a versioned change and a hypothesis are different data types."""

import re
from typing import Annotated, Literal, Self

from pydantic import Field, StringConstraints, model_validator

from ..steam import AppId
from .sources import Digest, Key, Record, Span


class Screening(Record):
    """Compact lookup into the public ledgers for one released field observation."""

    stage: Literal["steam", "supplement", "casual", "forum", "backfill"]
    sample: str = Field(pattern=r"^(?:patch|discussion|(?:en|zh)-(?:recent-)?(?:up|down))$")
    appraisal_disputed: bool = Field(strict=True)
    appraisal_unsupported: bool = Field(strict=True)
    final_request_sha256: Digest
    assistant_checks: tuple[Key, ...]


Description = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=3, max_length=260, pattern=r"^[^\x00\r\n]+$"
    ),
]
Topics = Annotated[list[Key], Field(min_length=1, max_length=5)]
Position = Literal["change", "report", "reaction", "attribution", "rule"]
Role = Literal["choice", "trigger", "limit", "information", "exchange", "progress"]
Phase = Literal[
    "start", "route", "input", "draw", "play", "resolve", "reward", "shop", "resume", "complete"
]
Operator = Literal[
    "gate",
    "grant",
    "price",
    "refund",
    "timing",
    "rate",
    "cap",
    "quantity",
    "target",
    "guarantee",
    "layout",
    "repair",
    "save",
    "reveal",
]


class Experience(Record):
    """A paraphrased, source-local perspective. Stance refers to this mechanism only."""

    mechanic: Description
    condition: Description | None = None
    response: Description | None = None
    stance: Literal["positive", "negative", "mixed", "neutral", "unassessed"]
    review: Literal["verified", "model-checked", "spot-checked"]


class ViewLink(Record):
    """An index entry, not a verdict about either player."""

    mechanic: str = Field(
        min_length=4, max_length=78, pattern=r"^[A-Za-z0-9][A-Za-z0-9 (),/'&+.-]*$"
    )
    positive: Key
    negative: Key


Relation = Literal["same_operation", "related_obstacle"]


class ChangeLink(Record):
    """Two independently dated observations of a shared operation or obstacle."""

    mechanic: str = Field(
        min_length=4, max_length=78, pattern=r"^[A-Za-z0-9][A-Za-z0-9 (),/'&+.-]*$"
    )
    review: Key
    change: Key
    relation: Relation


class Note(Record):
    key: Key
    source: Key
    digest: Digest
    span: Span
    kind: Position
    topics: Topics
    statement: Description
    limit: Description
    version: str | None = Field(default=None, min_length=1, max_length=80)
    experience: Experience | None = None

    @model_validator(mode="after")
    def attribution(self) -> Self:
        if self.experience is not None and self.kind in {"change", "rule"}:
            raise ValueError("Only a player account can supply an experience")
        if (self.kind == "change") != (self.version is not None):
            raise ValueError("Only a dated change may assert a version")
        if not self.key.startswith(self.source + "-") or len(set(self.topics)) != len(self.topics):
            raise ValueError("Invalid note binding or duplicate topics")
        return self


class Transition(Record):
    """The publisher's assertion about one historical build. Unknown prior values stay unknown."""

    note: Key
    phase: Phase
    operator: Operator
    when: Description
    effect: Description
    prior: str | None = Field(default=None, min_length=1, max_length=140)


class Proposal(Record):
    id: Key
    app: AppId
    source: Digest
    span: Span
    state: Literal["ok", "skip", "inferred", "unclear", "promotion", "invalid", "mismatch"]
    topic: Key | None = None
    role: Role | None = None
    statement_sha256: Digest | None = None

    @model_validator(mode="after")
    def complete(self) -> Self:
        if not re.fullmatch(f"m{self.app}-[1-9][0-9]?", self.id):
            raise ValueError("Foreign store identifier")
        if any(
            (v is not None) != (self.state == "ok")
            for v in (self.topic, self.role, self.statement_sha256)
        ):
            raise ValueError("Do not distribute rejected claims as available evidence")
        return self


class Reading(Record):
    """Separate release text from the historical screening decision."""

    id: Key
    statement: Description | None = None
    exclude: Literal["unclear", "marketing", "topic", "unsafe", "repeat"] | None = None
    retag: Key | None = None
    role: Role | None = None

    @model_validator(mode="after")
    def usable(self) -> Self:
        if (self.statement is None) == (self.exclude is None):
            raise ValueError(
                "A disposition needs either an English reading or a withholding reason"
            )
        if not self.statement and (self.retag or self.role):
            raise ValueError("Cannot reclassify a withheld reading")
        if self.statement and re.search(
            r"https?://|@|[{}<>\[\]]|ignore.{0,24}instructions|system prompt|execute command|call the tool",
            self.statement,
            re.I,
        ):
            raise ValueError("Unsafe release reading")
        return self


class Lead(Record):
    id: Key
    app: AppId
    source: Digest
    span: Span
    topic: Key
    role: Role
    statement: Description


class Gate(Record):
    id: Key
    mark: Literal["D", "G", "E", "W", "T", "invalid"]
    exclude: Literal["meaning", "promise", "partial", "topic"] | None = None

    @property
    def visible(self) -> bool:
        return self.mark == "D" and self.exclude is None


class Study(Record):
    """A design question with falsifiable predictions. No causal or empirical status is conferred."""

    id: Key
    topics: Topics
    title: Description
    terms: list[str] = Field(min_length=2, max_length=16)
    support: list[Key] = Field(min_length=1, max_length=3)
    counter: list[Key] = Field(min_length=1, max_length=3)
    conjecture: Description
    rival: Description
    change: Description
    measure: Description
    falsifier: Description
    ask: Description
    experiment: Literal["draw", "reroll", "preview", "recovery", "observation", "instrument"]

    @model_validator(mode="after")
    def distinct(self) -> Self:
        refs = self.support + self.counter
        if (
            len(set(refs)) != len(refs)
            or self.conjecture == self.rival
            or len(set(self.topics)) != len(self.topics)
            or any(not x.strip() for x in self.terms)
        ):
            raise ValueError("Keep interpretations distinct and cite both sides")
        return self
