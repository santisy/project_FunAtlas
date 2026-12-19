"""A maker-owned, bounded replay experiment. The caller is responsible for playing the build."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Self

from pydantic import Field, StrictBool, model_validator

from funatlas.studio.sources import Digest, Key, Record

from ..common import check, digest
from ..lab.checks import Condition, Input, State, check_value
from ..lab.paths import Actions, Path
from ..outcomes.compare import OutcomeSession
from .explore import Priority, Search, Walk

MAX_CASES = 4
MAX_OBSERVATIONS = 2048
MAX_POSITIONS = 16384


class Setup(Record):
    """First call only. State the reset, goal and maximum number of additional runs."""

    reset: Key
    origin: Literal["hypothetical", "maker_report", "replay_reference"]
    goal: Condition
    extra_runs: int = Field(strict=True, ge=0, le=MAX_OBSERVATIONS - 1)

    @model_validator(mode="after")
    def fixed(self) -> Self:
        if isinstance(self.goal.value, Input):
            raise ValueError("Use a fixed terminal condition")
        return self


class Observation(Record):
    """Give one actual playthrough in order, including the initial menu before the first input."""

    reset: Key
    control: Literal["player", "chance_or_opponent", "unknown"]
    deterministic: StrictBool
    complete_menus: StrictBool
    ended: StrictBool
    path: Path
    menus: list[Actions] = Field(min_length=1, max_length=24)
    terminal: State
    artifact: Digest | None = None

    @model_validator(mode="after")
    def acted(self) -> Self:
        if len(self.path) != len(self.menus):
            raise ValueError("Include every menu")
        for command, menu in zip(self.path, self.menus, strict=True):
            if len(menu) != len(set(menu)) or command not in menu:
                raise ValueError("Expected a legal move at every turn")
        return self


class Experiment(Record):
    revision: Digest
    case: Key
    priority: Priority
    setup: Setup | None = None
    previous: Digest | None = None
    run: Observation

    @model_validator(mode="after")
    def link(self) -> Self:
        if (self.setup is None) == (self.previous is None):
            raise ValueError("Start with setup, then supply previous")
        return self


class Recovery(Record):
    path: Path
    first_change: int
    changes: int
    proven: bool


class Instruction(Record):
    prefix: Path
    try_suffix: Path


class Bound(Record):
    change_by: int
    at_least_edits: int
    failed_prefix: Path
    failed_endings: int


Status = Literal[
    "next",
    "confirmed",
    "budget_exhausted",
    "already_won",
    "no_win",
    "unconfirmed",
    "incomplete",
    "inconsistent",
    "limit",
]


class Review(Record):
    revision: Digest
    case: Key
    priority: Priority
    setup: Setup
    receipt: Digest
    status: Status
    extra_used: int
    remaining: int
    original: Path
    distinct_endings: int | None = None
    open_edges: int | None = None
    bound: Bound | None = None
    latest: Recovery | None = None
    fewest: Recovery | None = None
    next_run: Instruction | None = None
    issue_at: Path | None = None
    reason: str | None = None
    guidance: str = (
        "A next run starts at the identical reset. Enter prefix, then use try_suffix by position "
        "where legal and the first legal label otherwise. Stop at the actual ending. Report "
        "the real menus and inputs. For this deterministic scenario the bound applies to any "
        "winning alternative, even before one is observed. A witness is optimal only for its "
        "named condition when proven is true. Count changed positions and extra trailing inputs. "
        "A contradiction withdraws earlier claims for this case. Treat incomplete or uncertain "
        "experiments as stopped. No game is launched and no player preference is inferred."
    )


@dataclass(slots=True)
class Trial:
    setup: Setup
    original: tuple[str, ...]
    used: int = 0
    receipt: str | None = None
    stopped: bool = False
    search: Search | None = None

    def assess(self, request: Experiment) -> Review:
        sample = request.run
        scenario = self.setup

        def reply(status: Status, **extra):
            remaining = scenario.extra_runs - self.used
            self.stopped = remaining == 0 or status not in ("next", "confirmed")
            result = dict(
                revision=request.revision,
                case=request.case,
                priority=request.priority,
                setup=scenario.model_dump(),
                status=status,
                original=list(self.original),
                extra_used=self.used,
                remaining=remaining,
                **extra,
            )
            receipt = digest(["replay-query-v1", request.model_dump(), result])
            answer = Review(receipt=receipt, **result)
            self.receipt = receipt
            return answer

        if sample.reset != scenario.reset:
            return reply("inconsistent", issue_at=[], reason="reset_changed")
        if sample.control != "player" or not sample.deterministic or not sample.complete_menus:
            return reply(
                "unconfirmed", reason="Require deterministic player actions and complete menus"
            )
        if not sample.ended:
            return reply("incomplete", issue_at=sample.path, reason="Missing actual ending")
        won, why = check_value(scenario.goal, sample.terminal, {})
        if won is None:
            return reply("incomplete", issue_at=sample.path, reason=why)
        walk = Walk(
            tuple(sample.path),
            tuple(tuple(v) for v in sample.menus),
            won,
            digest(sample.model_dump()["terminal"]),
        )
        if self.search is None:
            if won:
                return reply("already_won", distinct_endings=1)
            self.search = Search(walk)
        else:
            self.search.add(walk)
        search = self.search
        if search.conflict:
            return reply(
                "inconsistent", issue_at=list(search.conflict.prefix), reason=search.conflict.kind
            )
        counts = dict(distinct_endings=len(search.ends), open_edges=len(search.open))
        if len(search.known) + len(search.ends) + len(search.open) > MAX_POSITIONS:
            return reply("limit", reason="Use a smaller local decision", **counts)
        if not search.best and not search.open:
            return reply("no_win", **counts)

        def example(name):
            if name not in search.best:
                return None
            row = search.best[name]
            return dict(
                path=list(row.path),
                first_change=row.first,
                changes=row.changes,
                proven=search.proved(name),
            )

        bounds = [
            x
            for x in (search.frontier("latest"), search.frontier("fewest"), *search.best.values())
            if x
        ]
        step = max(d.first for d in bounds)
        prefix = self.original[:step]
        limit = dict(
            change_by=step,
            at_least_edits=min(d.changes for d in bounds),
            failed_prefix=list(prefix),
            failed_endings=sum(p[:step] == prefix for p in search.ends),
        )
        proposed = search.next_move(request.priority)
        next_run = None
        if proposed is None:
            result = "confirmed"
        elif self.used >= scenario.extra_runs:
            result = "budget_exhausted"
        else:
            result = "next"
            next_run = dict(prefix=list(proposed[0]), try_suffix=list(proposed[1]))
        return reply(
            result,
            **counts,
            bound=limit,
            latest=example("latest"),
            fewest=example("fewest"),
            next_run=next_run,
        )


class ProbeSession(OutcomeSession):
    """At most four independent replay investigations per brief, with a hash chain per case."""

    def __init__(self, book):
        super().__init__(book)
        self.trials: dict[str, Trial] = {}

    def set_brief(self, request):
        result = super().set_brief(request)
        self.trials.clear()
        return result

    def probe(self, request: Experiment) -> Review:
        check(self.version == request.revision, "Read the latest brief revision")
        prior = self.trials.get(request.case)
        if prior:
            check(not prior.stopped, "This replay case is closed")
            check(prior.receipt == request.previous, "Supply the latest replay receipt")
            trial = prior
        else:
            check(request.setup is not None, "Unknown replay case for this revision")
            check(len(self.trials) < MAX_CASES, "Replay case limit reached")
            trial = Trial(request.setup.model_copy(deep=True), tuple(request.run.path))
        check(
            (trial.setup.origin == "replay_reference") == (request.run.artifact is not None),
            "Include an artifact for each replay reference only",
        )
        if prior:
            trial.used += 1
        result = trial.assess(request)
        self.trials[request.case] = trial
        return result
