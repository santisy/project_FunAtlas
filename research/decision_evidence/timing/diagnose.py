"""Return an auditable intervention point on a submitted run, with optional cue diagnostics."""

from __future__ import annotations

from typing import Literal, Self

from pydantic import Field, model_validator

from funatlas.studio.sources import Digest, Record

from ..common import check, digest
from ..lab.checks import Amount, Condition
from ..lab.paths import Actions, Path, Prefix, Signal, order
from ..outcomes.compare import OutcomeSession, Snapshot
from ..questions.observe import Index
from .limits import Limits, Part, explain


class Attempt(Record):
    revision: Digest
    tree: Digest
    path: Path
    control: Literal["player", "unknown", "chance_or_opponent"]
    horizon: int = Field(default=1, strict=True, ge=1, le=24)
    requirements: list[Part] = Field(default_factory=list, max_length=8)

    @model_validator(mode="after")
    def names(self) -> Self:
        if len({r.name for r in self.requirements}) != len(self.requirements):
            raise ValueError("Use distinct named requirements")
        return self


class Forecast(Record):
    status: Literal[
        "all_live", "closed", "leaders_live", "mixed_leaders", "all_leaders_close", "incomplete"
    ]
    signal: Signal
    scores: dict[str, Amount] | None = None
    leaders: Actions = Field(default_factory=list)
    live: Actions = Field(default_factory=list)
    ties_across_outcomes: bool | None = None
    next_check: Path | None = None
    missing: str | None = None


class Diagnosis(Record):
    attempt: Attempt
    receipt: Digest
    origin: str
    artifact: Digest | None
    goal: Condition
    status: Literal[
        "success", "closed_at_start", "last_chance", "incomplete", "unconfirmed_control"
    ]
    decision: Path | None
    move: int | None
    failed_prefix: Path | None
    closed_endings: int | None
    alternative_wins: int | None
    winning_example: Path | None
    possible_moves: Actions
    same_suffix_moves: Actions
    progress: Forecast | None
    requirements: Limits | None
    next_check: Path | None
    missing: str | None
    guidance: str = (
        "The move number starts at one. A prompt intended to rescue this run must be visible "
        "before committing that move. The example can require different later choices. "
        "Same suffix means identical action labels only. Cards at those positions may change. "
        "Progress ranks the best value attainable within the requested number of choices, "
        "stopping at an earlier ending. Missing scores are distinct from unknown timing. "
        "Each conflict is an inclusion-minimal set of requirements that cannot all be met below "
        "the failed prefix. Its without values index zero-based examples on the same branch. "
        "No inference about perceived difficulty, player strategy or the benefit of a hint."
    )


def forecast(sample: Snapshot, index: Index, p: Prefix, horizon: int) -> Forecast | None:
    signal = sample.report.signal
    if not signal:
        return None
    top = max if signal.prefer == "larger" else min
    scores = {}
    moves = sample.menus[p]
    available = [a for a in moves if (*p, a) in index.continuations]
    for a in moves:
        pending = [(*p, a)]
        values = []
        while pending:
            path = pending.pop()
            if sample.menus[path] and len(path) - len(p) < horizon:
                pending.extend((*path, v) for v in sample.menus[path])
                continue
            state = index.values[path] if sample.menus[path] else sample.endings[path][1]
            value = state.get(signal.field)
            if not isinstance(value, Amount) or value.unit != signal.unit:
                return Forecast(
                    status="incomplete",
                    signal=signal,
                    live=available,
                    next_check=list(path),
                    missing="Expected " + signal.field + " in " + signal.unit,
                )
            values.append(value.value)
        scores[a] = top(values)
    best = top(scores.values())
    leaders = [a for a in moves if scores[a] == best]
    shared = set(available).intersection(leaders)
    if not available:
        label = "closed"
    elif len(available) == len(moves):
        label = "all_live"
    elif not shared:
        label = "all_leaders_close"
    elif len(shared) < len(leaders):
        label = "mixed_leaders"
    else:
        label = "leaders_live"
    tied = bool({scores[a] for a in available} & {scores[a] for a in moves if a not in available})
    return Forecast(
        status=label,
        signal=signal,
        scores={k: Amount(value=v, unit=signal.unit) for k, v in scores.items()},
        leaders=leaders,
        live=available,
        ties_across_outcomes=tied,
    )


def diagnose(session: OutcomeSession, attempt: Attempt) -> Diagnosis:
    check(session.version == attempt.revision, "Read the latest brief revision")
    check(attempt.tree in session.samples, "Unknown playtest receipt for this revision")
    sample = session.samples[attempt.tree]
    index = session.trees[attempt.tree]
    report = sample.report
    path = tuple(attempt.path)

    def reply(status, **kwargs):
        data = dict(
            attempt=attempt.model_dump(),
            origin=report.origin,
            artifact=report.artifact,
            goal=report.goal.model_dump(),
            status=status,
            decision=None,
            move=None,
            failed_prefix=None,
            closed_endings=None,
            alternative_wins=None,
            winning_example=None,
            possible_moves=[],
            same_suffix_moves=[],
            progress=None,
            requirements=None,
            next_check=None,
            missing=None,
        )
        data.update(kwargs)
        return Diagnosis(**data, receipt=digest(["timing-v1", data]))

    if attempt.control != "player":
        return reply("unconfirmed_control")
    if report.root.gaps:
        return reply("incomplete", next_check=report.root.next_check, missing=report.root.missing)
    check(path in sample.endings, "Supply a completed observed route")
    if sample.endings[path][0]:
        return reply("success")
    if not report.root.reached:
        limits = explain(sample, attempt.requirements, ())
        return reply(
            "closed_at_start",
            failed_prefix=[],
            closed_endings=report.root.missed,
            requirements=limits.model_dump() if limits else None,
        )

    # Only a terminal loss in a complete tree with a winning root reaches this loop.
    step = next(i for i in range(1, len(path) + 1) if path[:i] not in index.continuations)
    p = path[: step - 1]
    failed = path[:step]
    actions = [a for a in sample.menus[p] if (*p, a) in index.continuations]
    witness = min((index.continuations[(*p, a)] for a in actions), key=order)
    suffix = [a for a in actions if sample.endings.get((*p, a, *path[step:]), (False,))[0]]
    closed = alternatives = 0
    for route, (won, _) in sample.endings.items():
        closed += int(route[:step] == failed)
        alternatives += int(won and route[: step - 1] == p)
    signal = forecast(sample, index, p, attempt.horizon)
    limits = explain(sample, attempt.requirements, failed)
    return reply(
        "last_chance",
        decision=list(p),
        move=step,
        failed_prefix=list(failed),
        closed_endings=closed,
        alternative_wins=alternatives,
        winning_example=list(witness),
        possible_moves=actions,
        same_suffix_moves=suffix,
        progress=signal.model_dump() if signal else None,
        requirements=limits.model_dump() if limits else None,
    )
