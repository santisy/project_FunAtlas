"""Hold one maker brief per client and invalidate advice when its inputs change."""

from __future__ import annotations

from collections.abc import Callable
from functools import cached_property
from typing import Literal, Self

from pydantic import Field, model_validator

from funatlas.studio.project_notes import Line
from funatlas.studio.sources import Digest, Key, Record

from ..common import REVISION, check, digest
from .checks import Observation, Result, Rule, inspect
from .library import Card, Inspect, Locator, Opened, Released, Search, Text


class Brief(Record):
    project: Key
    build: Key
    question: Text
    rules: list[Rule] = Field(min_length=1, max_length=16)

    @model_validator(mode="after")
    def distinct(self) -> Self:
        if len(set(x.name for x in self.rules)) != len(self.rules):
            raise ValueError("Use unique project rules")
        return self


class SetBrief(Record):
    brief: Brief
    previous: Digest | None = None


class Analogy(Record):
    source: Locator
    parallel: Line
    difference: Line


class Idea(Record):
    name: Key
    change: Line
    prediction: Line
    reverse_if: Line
    analogies: list[Analogy] = Field(default_factory=list, max_length=6)


class Evidence(Record):
    origin: Literal["hypothetical", "maker_report", "replay_reference"]
    artifact: Digest | None = None
    observations: list[Observation] = Field(default_factory=list, max_length=96)

    @model_validator(mode="after")
    def identified(self) -> Self:
        if (self.origin == "replay_reference") != (self.artifact is not None):
            raise ValueError("Include an artifact digest only for a replay reference")
        return self


class Submission(Record):
    revision: Digest
    idea: Idea
    examples: Evidence
    replaces: Digest | None = None


class Challenge(Record):
    revision: Digest
    source: Locator
    objection: Line


class Hold(Record):
    code: Literal["changed_brief", "unavailable", "challenged", "changed_source"]
    key: Key | None = None
    concern: Line | None = None


class Header(Record):
    name: Key
    receipt: Digest
    status: Literal["withheld", "counterexample", "open", "within_sample"]
    holds: list[Hold]


class Progress(Record):
    dataset: Digest
    brief: Brief | None
    revision: Digest | None
    challenged: list[Key]
    reports: list[Header]
    guidance: str = (
        "The latest entries exist only in this local session. A challenge hides affected hypotheses. "
        "Changing rules or build invalidates earlier tests. No feedback enters the atlas."
    )


class Report(Header):
    revision: Digest
    origin: str
    artifact: Digest | None
    observation_digest: Digest
    checks: Result | None
    records: list[Card]
    distinct_documents: int
    maker_hypothesis: Idea | None
    guidance: str = (
        "This check evaluates the declared predicates against supplied examples. It cannot tell whether they "
        "encode the brief correctly or came from a real build. Inspect each trigger and unit. "
        "Only the original source records are evidence about other games. Analogies and predictions "
        "are the maker's hypotheses. Neither a citation nor a passed sample measures enjoyment."
    )


class Entry(Record):
    submitted: Submission
    receipt: Digest
    checks: Result


class Session:
    """The library can be shared. A session's inputs, history and exclusions cannot."""

    def __init__(self, book: Released | Callable[[], Released]):
        self._book = book
        self.brief: Brief | None = None
        self.version: str | None = None
        self.opened: set[str] = set()
        self.excluded: dict[str, str] = {}
        self.reports: dict[str, Entry] = {}

    @cached_property
    def book(self) -> Released:
        return self._book() if callable(self._book) else self._book

    def search(self, request: Search):
        return self.book.search(request, self.book.available(self.excluded))

    def open(self, request: Inspect) -> Opened:
        record = self.book.open(request, self.book.available(self.excluded))
        self.opened.add(record.source.receipt)
        return record

    def set_brief(self, request: SetBrief):
        check(request.previous == self.version, "Read the latest brief revision")
        brief = request.brief
        check(
            not self.brief or self.brief.project == brief.project,
            "Start a new session for another project",
        )
        self.version = digest(["design-brief-v1", self.version, brief.model_dump()])
        self.brief = brief.model_copy(deep=True)
        return self.status()

    def _resolved(self, source, available):
        check(source.receipt in self.opened, "Open every cited record in this session")
        return self.book.open(source, available)

    def challenge(self, request: Challenge):
        check(request.revision == self.version, "Read the latest brief revision")
        self._resolved(request.source, self.book.available(self.excluded))
        self.excluded[request.source.key] = request.objection
        return self.status()

    def _render(self, entry, available):
        item = entry.submitted
        holds = []
        cards = []
        documents = set()
        if item.revision != self.version:
            holds.append(Hold(code="changed_brief"))
        for analogy in item.idea.analogies:
            source = analogy.source
            k = source.key
            if k in self.excluded:
                holds.append(Hold(code="challenged", key=k, concern=self.excluded[k]))
            elif k not in available:
                holds.append(Hold(code="unavailable", key=k))
            else:
                opened = self.book.open(Inspect(key=k), available)
                if opened.source != source:
                    holds.append(Hold(code="changed_source", key=k))
                else:
                    cards.append(self.book.card(k))
                    documents.add(opened.document)
        status = "open"
        if holds:
            status = "withheld"
        elif entry.checks.status == "breach":
            status = "counterexample"
        elif entry.checks.status == "within_sample":
            status = "within_sample"
        return Report(
            name=item.idea.name,
            receipt=entry.receipt,
            status=status,
            holds=holds,
            revision=item.revision,
            origin=item.examples.origin,
            artifact=item.examples.artifact,
            observation_digest=digest(item.examples.model_dump()),
            checks=entry.checks if self.version == item.revision else None,
            records=cards,
            distinct_documents=len(documents),
            maker_hypothesis=item.idea if status == "within_sample" else None,
        )

    def assess(self, item: Submission):
        check(self.brief and item.revision == self.version, "Read the latest brief revision")
        name = item.idea.name
        previous = self.reports.get(name)
        check(previous or len(self.reports) < 24, "Session report limit reached")
        check((previous.receipt if previous else None) == item.replaces, "Report changed")
        available = self.book.available(self.excluded) if item.idea.analogies else frozenset()
        seen = set()
        for dependency in item.idea.analogies:
            source = dependency.source
            check(source.key not in seen, "Use each source once")
            self._resolved(source, available)
            seen.add(source.key)
        results = inspect(self.brief.rules, item.examples.observations)
        entry = Entry(
            submitted=item.model_copy(deep=True),
            checks=results,
            receipt=digest(
                ["decision-check-v1", REVISION, item.model_dump(), results.model_dump()]
            ),
        )
        result = self._render(entry, available)
        self.reports[name] = entry
        return result.model_copy(deep=True)

    def review(self, name):
        check(name in self.reports, "Unknown proposal")
        entry = self.reports[name]
        available = (
            self.book.available(self.excluded) if entry.submitted.idea.analogies else frozenset()
        )
        return self._render(entry, available).model_copy(deep=True)

    def status(self):
        dependent = any(entry.submitted.idea.analogies for entry in self.reports.values())
        available = self.book.available(self.excluded) if dependent else frozenset()
        headers = []
        for r in self.reports.values():
            view = self._render(r, available)
            headers.append(
                Header(name=view.name, receipt=view.receipt, status=view.status, holds=view.holds)
            )
        return Progress(
            dataset=REVISION,
            brief=self.brief.model_copy(deep=True) if self.brief else None,
            revision=self.version,
            challenged=sorted(self.excluded),
            reports=headers,
        )
