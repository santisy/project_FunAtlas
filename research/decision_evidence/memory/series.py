"""A single private ledger of measured replays, never a store of recommendations."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Self

from pydantic import Field, model_validator

from funatlas.studio.sources import Digest, Key, Record

from ..common import check, digest
from ..lab.checks import Condition, Input, check_value
from ..probes.explore import Priority, Route, Search, Walk, check_walk
from ..probes.profile import (
    MAX_POSITIONS,
    Experiment,
    Observation,
    ProbeSession,
    Review,
    Setup,
    Trial,
)

MAX_QUESTIONS = 32
MAX_EXTRA = 63


class Scope(Record):
    """Hash the exact game and the reset specification, including rule options and seed."""

    build_sha256: Digest
    reset_sha256: Digest
    reset: Key
    goal: Condition

    @model_validator(mode="after")
    def fixed(self) -> Self:
        if isinstance(self.goal.value, Input):
            raise ValueError("Use one fixed terminal condition")
        return self


class Start(Record):
    priority: Priority
    extra_runs: int = Field(strict=True, ge=0, le=MAX_EXTRA)


class Request(Record):
    revision: Digest
    scope: Scope
    action: Literal["observe", "read", "withdraw"]
    previous: Digest | None = None
    start: Start | None = None
    run: Observation | None = None
    question: int | None = Field(default=None, strict=True, ge=1, le=MAX_QUESTIONS)
    concern: Key | None = None

    @model_validator(mode="after")
    def fields(self) -> Self:
        if self.action == "observe":
            if not self.run or not self.run.artifact or self.question or self.concern:
                raise ValueError("Include a replay reference and its artifact digest")
        elif self.action == "read":
            if self.run or self.start or self.concern or self.previous:
                raise ValueError("Read by question number or request the current answer")
        elif self.run or self.start or self.question or not self.concern or not self.previous:
            raise ValueError("Withdraw with the latest head and a concern code")
        return self


class Reply(Record):
    revision: Digest
    scope: Scope
    head: Digest
    state: Literal["active", "withdrawn"]
    question: int | None
    supplied: int
    additional: int
    distinct: int
    reused_at_start: int | None
    report: Review | None
    reason: str | None = None
    issue_at: list[Key] | None = None
    guidance: str = (
        "Pass the outer head as previous on the next write. Start only on a new question. "
        "Read again before acting. A withdrawal invalidates the whole series. Only completed "
        "observations carry across questions. Caller-supplied digests bind declarations. "
        "The process cannot authenticate the game, reset, menus or recording."
    )


@dataclass
class Pending:
    trial: Trial
    priority: Priority
    reused: int


class Series:
    """One scope with an append-only chain. No caller-provided locations are opened."""

    def __init__(self, scope: Scope):
        self.scope = scope.model_copy(deep=True)
        self.head = None
        self.known: dict[Route, Route] = {}
        self.ends: dict[Route, tuple[bool, str]] = {}
        self.history: dict[Route, Walk] = {}
        self.artifacts: dict[str, Route] = {}
        self.answers: dict[int, tuple[Review, int]] = {}
        self.active: Pending | None = None
        self.failed: tuple[str, Route | None] | None = None
        self.additional = 0

    def reply(self, request: Request) -> Reply:
        number = request.question or len(self.answers)
        report = reused = None
        why = at = None
        if self.failed:
            why, at = self.failed
        else:
            check(number in self.answers, "Unknown playtest question")
            report, reused = self.answers[number]
        return Reply(
            revision=request.revision,
            scope=self.scope,
            head=self.head,
            state="withdrawn" if self.failed else "active",
            question=None if self.failed else number,
            supplied=len(self.answers),
            additional=self.additional,
            distinct=len(self.ends),
            reused_at_start=reused,
            report=report,
            reason=why,
            issue_at=list(at) if at is not None else None,
        ).model_copy(deep=True)

    def withdraw(self, request: Request, reason: str, path: Route | None = None) -> Reply:
        self.head = digest(["replay-series-stop-v1", request.model_dump(), reason, path])
        self.failed = reason, path
        self.active = None
        return self.reply(request)

    def apply(self, request: Request) -> Reply:
        check(self.scope == request.scope, "Scope changed. Submit a new design brief.")
        if request.action == "read":
            return self.reply(request)
        check(not self.failed, "This series is withdrawn")
        check(request.previous == self.head, "Supply the latest series head")
        if request.action == "withdraw":
            return self.withdraw(request, "caller-" + request.concern)
        if request.start:
            check(self.active is None, "Finish the current question")
            check(len(self.answers) < MAX_QUESTIONS, "Playtest series full")
        else:
            check(self.active is not None, "Begin a new playtest question")
        run = request.run
        path = tuple(run.path)
        if run.reset != self.scope.reset:
            return self.withdraw(request, "reset_changed")
        if run.control != "player" or not run.deterministic or not run.complete_menus:
            return self.withdraw(request, "unverified_controls")
        won, why = check_value(self.scope.goal, run.terminal, {})
        if not run.ended or won is None:
            return self.withdraw(request, why or "incomplete_run", path)
        walk = Walk(
            path, tuple(tuple(m) for m in run.menus), won, digest(run.model_dump()["terminal"])
        )
        issue = check_walk(walk, self.known, self.ends)
        if issue:
            return self.withdraw(request, issue.kind, issue.prefix)
        if self.artifacts.get(run.artifact, path) != path:
            return self.withdraw(request, "artifact_reused_for_different_path", path)

        # Rebuild ranks relative to the new original. Previous wins need no repair.
        if start := request.start:
            number = len(self.answers) + 1
            config = Setup(
                reset=self.scope.reset,
                goal=self.scope.goal,
                origin="replay_reference",
                extra_runs=start.extra_runs,
            )
            trial = Trial(config, path)
            reused = 0
            if not won:
                trial.search = Search(walk)
                for previous in self.history.values():
                    if previous.path != path:
                        trial.search.add(previous)
                        reused += 1
            self.active = Pending(trial, start.priority, reused)
        else:
            number = len(self.answers)
            self.active.trial.used += 1
            self.additional += 1
        current = self.active
        t = current.trial
        request_for_trial = Experiment(
            revision=request.revision,
            case=f"series-{number}",
            priority=current.priority,
            run=run,
            setup=t.setup if start else None,
            previous=t.receipt,
        )
        report = t.assess(request_for_trial)
        if report.status not in {"confirmed", "already_won", "no_win", "budget_exhausted", "next"}:
            return self.withdraw(request, report.reason or report.status)
        self.answers[number] = report, current.reused
        self.artifacts[run.artifact] = path
        if path not in self.history:
            self.history[path] = walk
            self.ends[path] = won, walk.measurement
            for i, menu in enumerate(walk.menus):
                self.known[path[:i]] = tuple(sorted(menu))
        if len(self.known) + len(self.ends) > MAX_POSITIONS:
            return self.withdraw(request, "position_limit")
        if report.status != "next":
            self.active = None
        self.head = digest(
            ["replay-series-v1", request.model_dump(), report.receipt, number, current.reused]
        )
        return self.reply(request)


class SeriesSession(ProbeSession):
    def __init__(self, book):
        super().__init__(book)
        self.series: Series | None = None

    def set_brief(self, request):
        result = super().set_brief(request)
        self.series = None
        return result

    def follow(self, request: Request) -> Reply:
        check(request.revision == self.version, "Read the latest brief revision")
        if self.series is None:
            check(
                request.start is not None and request.previous is None,
                "Begin a new playtest series",
            )
            self.series = Series(request.scope)
        return self.series.apply(request)
