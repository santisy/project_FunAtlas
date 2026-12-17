"""Ask for observations that could change an edit under explicit maker assumptions."""

from __future__ import annotations

import json
from hashlib import sha256
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from .project_notes import Line
from .sources import Digest, Key, Record

Names = Annotated[list[Key], Field(min_length=1, max_length=10)]


class Scenario(Record):
    """These are conditional judgments from the maker. An edit can satisfy several cases."""

    assumption: Line
    acceptable: Names

    @model_validator(mode="after")
    def once(self) -> Self:
        if len(set(self.acceptable)) != len(self.acceptable):
            raise ValueError("List each acceptable proposal once")
        return self


class Probe(Record):
    """One question or replay. For each scenario, name every possible observable answer."""

    instruction: Line
    cost: int = Field(ge=1, le=100, strict=True)
    possible: dict[Key, Names] = Field(min_length=1, max_length=10)

    @model_validator(mode="after")
    def signals(self) -> Self:
        if any(len(outputs) != len(set(outputs)) for outputs in self.possible.values()):
            raise ValueError("Duplicate outcome")
        if len(set().union(*self.possible.values())) > 10:
            raise ValueError("Use up to ten outcomes per check")
        return self


class Plan(Record):
    goal: Line
    build: Key
    edits: dict[Key, Line] = Field(min_length=1, max_length=10)
    scenarios: dict[Key, Scenario] = Field(min_length=1, max_length=10)
    probes: dict[Key, Probe] = Field(max_length=12)
    budget: int = Field(ge=0, le=1200, strict=True)

    @model_validator(mode="after")
    def links(self) -> Self:
        if any(not set(s.acceptable) <= self.edits.keys() for s in self.scenarios.values()):
            raise ValueError("An acceptable edit is missing")
        if any(probe.possible.keys() != self.scenarios.keys() for probe in self.probes.values()):
            raise ValueError("Cover every scenario in each probe")
        return self

    @property
    def identity(self) -> str:
        payload = json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
        return sha256(payload.encode()).hexdigest()


class Observation(Record):
    probe: Key
    outcome: Key


class Request(Record):
    plan: Plan
    observed: list[Observation] = Field(default_factory=list, max_length=12)
    identity: Digest | None = None

    @model_validator(mode="after")
    def compatible(self) -> Self:
        if (self.identity is not None or self.observed) and self.identity != self.plan.identity:
            raise ValueError("Supply the unchanged plan and its identity with observations")
        names = {r.probe for r in self.observed}
        if not names <= self.plan.probes.keys() or len(names) != len(self.observed):
            raise ValueError("Each observation must name a different available probe")
        if sum(self.plan.probes[n].cost for n in names) > self.plan.budget:
            raise ValueError("Observations exceed the declared budget")
        return self


class Branch(Record):
    surviving: list[Key]
    compatible_edits: list[Key]
    further_cost: int
    next_probe: Key | None


class Step(Record):
    probe: Key
    instruction: str
    cost: int
    outcomes: dict[Key, Branch]


class Guidance(Record):
    identity: Digest
    status: Literal["ready", "test", "over_budget", "indistinguishable", "contradiction"]
    remaining_budget: int
    surviving: list[Key]
    compatible_edits: list[Key]
    required_budget: int | None
    next_step: Step | None
    conflict: list[Key]
    explanation: str
    limits: str = (
        "Conditional on the listed possibilities, static build and maker-defined acceptable edits. "
        "Each question is used at most once. Every combination of allowed outcomes within one "
        "scenario is considered possible. Only observations entered by the caller narrow the set. "
        "These inputs do not establish a player's intentions, preferences or the effectiveness of an edit. "
        "When more outcomes could occur, add them to the plan and start again."
    )
