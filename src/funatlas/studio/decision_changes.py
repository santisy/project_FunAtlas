"""Compare two deterministic scenario exports by action prefix, including protected edits."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Literal, Self

from pydantic import Field, model_validator

from .bounded_choice import Divergence, MemoryReport, Recall, bounded
from .choice_audit import Bounds
from .choice_tree import ChoiceStudy, Name, Node, Outcome, Route, Seen
from .sources import Digest, Record

Lock = Literal["menus", "signals", "outcomes"]
FIELDS: tuple[Lock, ...] = ("menus", "signals", "outcomes")
Path = tuple[str, ...]


class Edit(Record):
    before: ChoiceStudy
    after: ChoiceStudy
    previous: Recall = 0
    preserve: list[Lock] = Field(default_factory=list, max_length=3)

    @model_validator(mode="after")
    def matching(self) -> Self:
        if {g.name for g in self.before.scenarios} != {g.name for g in self.after.scenarios}:
            raise ValueError("Use the same scenario names for both builds.")
        if len(set(self.preserve)) != len(self.preserve):
            raise ValueError("Do not repeat a protection.")
        return self


class View(Record):
    observed: Seen | None
    options: list[Name]
    outcome: Outcome | None


class Change(Record):
    prefix: Route
    before: View | None
    after: View | None


class Coverage(Record):
    identity: Digest
    build: Digest | None
    nodes: int
    unknown: int
    hindsight: Bounds
    full_history: Bounds
    restricted: Bounds
    cost_of_forgetting: Bounds
    search_complete: bool
    explored: int
    demonstrated_examples: list[Route]
    conflict_example: Divergence | None


class Impact(Record):
    scenarios: int
    previous: Recall
    preserved: list[Lock]
    violations: list[Lock]
    changes: dict[Lock, int]
    first_change: dict[Lock, Change]
    before: Coverage
    after: Coverage
    change_in_hindsight: Bounds
    change_in_full_history: Bounds
    change_in_restricted: Bounds
    result: Literal["protected_change", "increase", "decrease", "unchanged", "uncertain"]
    guidance: str


def _view(node: Node) -> View:
    return View(observed=node.seen, options=sorted(node.moves), outcome=node.outcome)


def _map(study: ChoiceStudy) -> dict[tuple[str, Path], View]:
    out = {}
    for s in study.scenarios:
        work: list[tuple[int, Path]] = [(0, ())]
        for i, path in work:
            node = s.nodes[i]
            out[s.name, path] = _view(node)
            work.extend((j, (*path, m)) for m, j in node.moves.items())
    return out


def _changed(x: View | None, y: View | None) -> Iterable[Lock]:
    if (x.options if x else []) != (y.options if y else []):
        yield "menus"
    if (x.observed if x else None) != (y.observed if y else None):
        yield "signals"
    if (x.outcome if x else None) != (y.outcome if y else None):
        yield "outcomes"


def _diff(edit: Edit) -> tuple[dict[Lock, int], dict[Lock, Change]]:
    a, b = _map(edit.before), _map(edit.after)
    counts = dict.fromkeys(FIELDS, 0)
    first: dict[Lock, Change] = {}
    for key in sorted(a.keys() | b.keys(), key=lambda p: (len(p[1]), p)):
        x, y = a.get(key), b.get(key)
        for label in _changed(x, y):
            counts[label] += 1
            if label not in first:
                name, moves = key
                first[label] = Change(
                    prefix=Route(scenario=name, moves=list(moves)), before=x, after=y
                )
    return counts, first


def _summary(study: ChoiceStudy, report: MemoryReport) -> Coverage:
    known, possible = report.demonstrated, report.optimistic
    return Coverage(
        identity=report.study,
        build=study.build,
        nodes=report.nodes,
        unknown=report.unknown,
        hindsight=report.hindsight,
        full_history=report.full_history,
        restricted=report.restricted,
        cost_of_forgetting=report.cost_of_forgetting,
        search_complete=known.solved and (possible is None or possible.solved),
        explored=known.explored + (possible.explored if possible else 0),
        demonstrated_examples=known.routes[:2],
        conflict_example=report.example,
    )


def _delta(a: Bounds, b: Bounds) -> Bounds:
    return Bounds(lower=b.lower - a.upper, upper=b.upper - a.lower)


def compare(edit: Edit) -> Impact:
    """Do not attribute a gain to the intended edit when protected choices have also changed."""
    edit = Edit.model_validate(edit.model_dump())
    changes, examples = _diff(edit)
    violations = [k for k in edit.preserve if changes[k]]
    a = _summary(edit.before, bounded(edit.before, edit.previous))
    b = _summary(edit.after, bounded(edit.after, edit.previous))
    difference = _delta(a.restricted, b.restricted)
    return Impact(
        scenarios=len(edit.before.scenarios),
        previous=edit.previous,
        preserved=[k for k in edit.preserve if not changes[k]],
        violations=violations,
        changes=changes,
        first_change=examples,
        before=a,
        after=b,
        change_in_hindsight=_delta(a.hindsight, b.hindsight),
        change_in_full_history=_delta(a.full_history, b.full_history),
        change_in_restricted=difference,
        result=(
            "protected_change"
            if violations
            else "increase"
            if difference.lower > 0
            else "decrease"
            if difference.upper < 0
            else "unchanged"
            if difference.lower == difference.upper == 0
            else "uncertain"
        ),
        guidance=(
            "The result compares the maximum number of scenarios won by a deterministic policy "
            "in each build, using the visible menu and observation plus up to previous past decisions. "
            "Menus include action names. Signals compare observation tokens. Outcomes compare "
            "terminal labels at each action prefix. Changes include added or removed prefixes. "
            "Only the submitted states and names have been checked. Unknown leaves or unfinished search "
            "can widen bounds. Stable totals can hide different winning routes. A conflict example "
            "concerns particular routes and steps counted from one. Verify exported visibility and "
            "branch coverage separately. No actual player performance or enjoyment is inferred."
        ),
    )
