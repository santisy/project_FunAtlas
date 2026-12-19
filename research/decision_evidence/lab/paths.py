"""Compute what remains possible after a move on a bounded set of observed input histories."""

from __future__ import annotations

from collections import defaultdict
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from funatlas.studio.sources import Digest, Key, Record

from ..common import check, digest
from .checks import Amount, Condition, Input, State, check_value

Path = Annotated[list[Key], Field(max_length=24)]
Actions = Annotated[list[Key], Field(max_length=24)]
Prefix = tuple[str, ...]


class Position(Record):
    path: Path
    state: State = Field(default_factory=dict)
    actions: Actions | None = None

    @model_validator(mode="after")
    def distinct(self) -> Self:
        if self.actions:
            if len(set(self.actions)) != len(self.actions):
                raise ValueError("Use unique action names at a position")
            if len(self.path) >= 24:
                raise ValueError("Omit actions at the observation horizon")
        return self


class Signal(Record):
    field: Key
    unit: Key
    prefer: Literal["larger", "smaller"]


class Paths(Record):
    revision: Digest
    origin: Literal["hypothetical", "maker_report", "replay_reference"]
    artifact: Digest | None = None
    goal: Condition
    signal: Signal | None = None
    positions: list[Position] = Field(min_length=1, max_length=2048)
    focus: Path = Field(default_factory=list)

    @model_validator(mode="after")
    def static_goal(self) -> Self:
        if isinstance(self.goal.value, Input):
            raise ValueError("Use a fixed terminal goal")
        if (self.origin == "replay_reference") != (self.artifact is not None):
            raise ValueError("Include an artifact digest only for a replay reference")
        return self


class Tally(Record):
    status: Literal["reachable", "closed", "unknown"]
    reached: int
    missed: int
    gaps: int
    witness: Path | None = None
    next_check: Path | None = None
    missing: str | None = None


class Branch(Record):
    action: Key
    signal: Amount | None
    result: Tally


class Decision(Record):
    path: Path
    result: Tally
    options: list[Branch]
    best_immediate: list[Key]
    closed_despite_alternative: list[Key]


class PathReport(Record):
    revision: Digest
    receipt: Digest
    origin: Literal["hypothetical", "maker_report", "replay_reference"]
    artifact: Digest | None
    goal: Condition
    signal: Signal | None
    observed: int
    root: Tally
    focus: Decision
    decisions_with_loss: int
    ranked_decisions: int
    unique_best_closes: int
    tied_best_includes_closed: int
    example: Decision | None
    guidance: str = (
        "Each count covers supplied histories from one start. Reachable has a witness. "
        "Closed requires all declared completions to miss. Gaps count unknown measurements, "
        "action sets or untried moves. The caller declares completeness. "
        "No probability, player experience or independent execution is inferred. "
        "The optional immediate ranking only compares observations in the requested unit."
    )


def order(path):
    return len(path), tuple(path)


def graph(positions: list[Position]):
    nodes = {tuple(p.path): p for p in positions}
    check(len(nodes) == len(positions) and () in nodes, "Supply one root and unique input paths")
    seen = defaultdict(set)
    for path in nodes:
        if not path:
            continue
        parent = nodes.get(path[:-1])
        check(parent is not None, "Supply every observed prefix")
        check(
            parent.actions is None or path[-1] in parent.actions, "Move outside the declared menu"
        )
        seen[path[:-1]].add(path[-1])
    # The union of observed children can never replace an unknown action set.
    choices = {p: sorted(n.actions if n.actions is not None else seen[p]) for p, n in nodes.items()}
    check(all(len(x) <= 24 for x in choices.values()), "Too many sibling actions")
    return nodes, choices


def gap(path: Prefix, reason: str):
    return Tally(
        status="unknown", reached=0, missed=0, gaps=1, next_check=list(path), missing=reason
    )


def combine(rows):
    reached = sum(r.reached for r in rows)
    missed = sum(r.missed for r in rows)
    gaps = sum(r.gaps for r in rows)
    first = min((r for r in rows if r.gaps), key=lambda r: order(r.next_check), default=None)
    return Tally(
        status="reachable" if reached else "unknown" if gaps else "closed",
        reached=reached,
        missed=missed,
        gaps=gaps,
        witness=min((r.witness for r in rows if r.witness is not None), key=order, default=None),
        next_check=first.next_check if first else None,
        missing=first.missing if first else None,
    )


def solve(goal, nodes, choices):
    """Visit each prefix once. Unobserved children cannot count as losses."""
    totals = {}
    for path in sorted(nodes, key=order, reverse=True):
        node = nodes[path]
        if node.actions == []:
            result, why = check_value(goal, node.state, {})
            if result is None:
                totals[path] = gap(path, why)
            else:
                totals[path] = Tally(
                    status="reachable" if result else "closed",
                    reached=int(result),
                    missed=int(not result),
                    gaps=0,
                    witness=list(path) if result else None,
                )
            continue
        parts = [gap(path, "unconfirmed action set")] if node.actions is None else []
        for action in choices[path]:
            child = (*path, action)
            if child not in totals:
                totals[child] = gap(child, "untried action")
            parts.append(totals[child])
        totals[path] = combine(parts)
    return totals


def decision(path, signal, nodes, choices, totals):
    options = []
    for action in choices[path]:
        child = (*path, action)
        state = nodes[child].state if child in nodes else {}
        value = state.get(signal.field) if signal else None
        valid = signal is not None and isinstance(value, Amount) and value.unit == signal.unit
        options.append(Branch(action=action, result=totals[child], signal=value if valid else None))
    best = []
    if (
        signal
        and len(options) > 1
        and nodes[path].actions is not None
        and all(x.signal is not None for x in options)
    ):
        reduce = max if signal.prefer == "larger" else min
        limit = reduce(x.signal.value for x in options)
        best = [x.action for x in options if x.signal.value == limit]
    blocked = []
    if totals[path].reached:
        blocked = [x.action for x in options if x.result.status == "closed"]
    return Decision(
        path=list(path),
        result=totals[path],
        options=options,
        best_immediate=best,
        closed_despite_alternative=blocked,
    )


def analyze(request: Paths, revision: str | None):
    check(revision == request.revision, "Read the latest brief revision")
    nodes, choices = graph(request.positions)
    focus = tuple(request.focus)
    check(focus in nodes, "Focus must be an observed position")
    totals = solve(request.goal, nodes, choices)
    unique = tied = mixed = ranked = 0
    first = None
    for p in sorted(nodes, key=order):
        if len(choices[p]) <= 1:
            continue
        d = decision(p, request.signal, nodes, choices, totals)
        mixed += bool(d.closed_despite_alternative)
        ranked += bool(d.best_immediate)
        if set(d.best_immediate).intersection(d.closed_despite_alternative):
            if len(d.best_immediate) == 1:
                first = first or d
                unique += 1
            else:
                tied += 1
    canonical = request.model_dump(exclude={"positions"})
    canonical["positions"] = [
        dict(
            path=list(p),
            state=nodes[p].model_dump()["state"],
            actions=choices[p] if nodes[p].actions is not None else None,
        )
        for p in sorted(nodes, key=order)
    ]
    return PathReport(
        revision=request.revision,
        receipt=digest(["design-paths-v1", canonical]),
        origin=request.origin,
        artifact=request.artifact,
        goal=request.goal,
        signal=request.signal,
        observed=len(nodes),
        root=totals[()],
        focus=decision(focus, request.signal, nodes, choices, totals),
        decisions_with_loss=mixed,
        ranked_decisions=ranked,
        unique_best_closes=unique,
        tied_best_includes_closed=tied,
        example=first,
    )
