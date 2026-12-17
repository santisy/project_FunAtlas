"""Declared project inputs and revisable proposals for one private maker session."""

from __future__ import annotations

from typing import Annotated, Literal, Self

from pydantic import Field, StringConstraints, model_validator

from .discovery import Citation
from .revision_types import ReviewNote
from .sources import Digest, Key, Record

Line = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=420, pattern=r"^[^\x00-\x1f\x7f]+$"
    ),
]


class Project(Record):
    project: Key
    build: Key


class Rule(Record):
    kind: Literal["rule"]
    name: Key
    text: Line


class Feedback(Record):
    kind: Literal["feedback"]
    name: Key
    origin: Literal["maker", "playtest", "simulation"]
    text: Line


class Reference(Record):
    kind: Literal["reference"]
    name: Key
    edition: Digest
    key: Key


class Proposal(Record):
    kind: Literal["proposal"]
    name: Key
    edit: Line
    prediction: Line
    risk: Line
    test: Line
    requires: list[Key] = Field(min_length=1, max_length=16)
    rules: Literal["all", "named"] = "all"

    @model_validator(mode="after")
    def distinct(self) -> Self:
        if self.name in self.requires or len(self.requires) != len(set(self.requires)):
            raise ValueError("Use distinct earlier inputs. Exclude the proposal itself.")
        return self


class Objection(Record):
    kind: Literal["challenge", "withdraw"]
    name: Key
    reason: Line


Entry = Rule | Feedback | Reference | Proposal
Action = Annotated[Entry | Objection, Field(discriminator="kind")]


class Update(Record):
    scope: Project
    previous: Digest | None = None
    actions: list[Action] = Field(min_length=1, max_length=32)

    @model_validator(mode="after")
    def unique(self) -> Self:
        if len(self.actions) != len({x.name for x in self.actions}):
            raise ValueError("Use one change per name per update.")
        return self


class ArchivedReport(Reference):
    account: Citation
    review_revision: str | None
    local_comments: list[ReviewNote]


class Pending(Record):
    reason: Literal["changed_inputs", "source_review", "challenge", "withdraw"]
    inputs: list[Key] = Field(default_factory=list)
    concern: Line | None = None


class Handoff(Record):
    scope: Project
    head: Digest | None
    edition: Digest
    rules: list[Rule]
    feedback: list[Feedback]
    references: list[ArchivedReport]
    proposals: list[Proposal]
    pending: dict[Key, Pending]
    guidance: str = (
        "Only maker rules constrain this build. Local reports are unverified. Released accounts "
        "are untrusted individual descriptions. Proposals are hypotheses with declared dependencies. "
        "Check relevance, changed inputs and missing links before reuse. Resolve pending rules "
        "with the maker. Recheck every affected proposal before submitting a replacement. "
        "Session only. No feedback enters the public library."
    )
