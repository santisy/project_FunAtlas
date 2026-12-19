"""Exact, bounded clarification on observable situations from a single start."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Hashable
from dataclasses import dataclass, field
from functools import cache
from typing import Literal

Outcome = Literal["preserve", "closed", "mixed", "incompatible"]


@dataclass(frozen=True)
class Situation:
    path: tuple[str, ...]
    menu: tuple[str, ...]
    wins: frozenset[str]
    values: dict[str, Hashable]


@dataclass(frozen=True)
class Policy:
    """An unresolved leaf is a refusal. It can never supply a suggested action."""

    outcome: Outcome
    count: int
    shared: tuple[str, ...] = ()
    ask: str | None = None
    branches: dict[Hashable, Policy] = field(default_factory=dict)
    resolved: int = 0
    total: int = 0
    worst: int = 0

    @property
    def score(self):
        return -self.resolved, self.total, self.worst, self.ask or ""

    @property
    def answers(self):
        return self.outcome in ("preserve", "closed")


def decision(rows: list[Situation]) -> Policy:
    """Do all these situations admit a common statement about one move?"""
    if not rows or any(s.menu != rows[0].menu for s in rows):
        raise ValueError("Use one nonempty group with a shared action menu")
    n = len(rows)
    closed = sum(not r.wins for r in rows)
    if closed == n:
        return Policy("closed", n, resolved=n)
    if closed:
        return Policy("mixed", n)
    shared = tuple(sorted(frozenset.intersection(*(s.wins for s in rows))))
    if not shared:
        return Policy("incompatible", n)
    return Policy("preserve", n, shared, resolved=n)


def strategy(rows: list[Situation], fields: tuple[str, ...]) -> Policy:
    """Each split costs one question for each member reaching it. At most six fields."""
    if len(fields) > 6 or len(set(fields)) != len(fields):
        raise ValueError("Use at most six distinct questions")

    @cache
    def search(indices: tuple[int, ...], remaining: tuple[str, ...]) -> Policy:
        base = decision([rows[i] for i in indices])
        if base.answers:
            return base
        best = base
        for f in remaining:
            groups = defaultdict(list)
            for i in indices:
                groups[rows[i].values[f]].append(i)
            if len(groups) < 2:
                continue
            rest = tuple(x for x in remaining if x != f)
            children = {value: search(tuple(items), rest) for value, items in groups.items()}
            plan = Policy(
                base.outcome,
                len(indices),
                ask=f,
                branches=children,
                resolved=sum(p.resolved for p in children.values()),
                total=len(indices) + sum(p.total for p in children.values()),
                worst=1 + max(p.worst for p in children.values()),
            )
            if plan.score < best.score:
                best = plan
        return best

    try:
        return search(tuple(range(len(rows))), tuple(sorted(fields)))
    finally:
        search.cache_clear()


def apply(plan: Policy | None, values: dict[str, Hashable]) -> tuple[Policy | None, int]:
    steps = 0
    while plan and plan.ask is not None:
        steps += 1
        plan = plan.branches.get(values[plan.ask])
    return plan, steps


def evidence(rows: list[Situation]):
    """Return a small certificate, including non-pairwise incompatibilities."""
    ordered = sorted(rows, key=lambda r: (len(r.path), r.path))
    first = ordered[0]
    if any(bool(r.wins) != bool(first.wins) for r in ordered):
        return [first, next(r for r in ordered if bool(r.wins) != bool(first.wins))]
    kept = [first]
    common = first.wins
    for other in ordered[1:]:
        if not common:
            break
        if common - other.wins:
            common = common & other.wins
            kept.append(other)
    return kept
