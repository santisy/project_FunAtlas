"""Bounds on recovery using completed actions and the menus actually observed so far."""

from __future__ import annotations

from dataclasses import dataclass
from heapq import heappop, heappush
from typing import Literal, NamedTuple

Route = tuple[str, ...]
Priority = Literal["latest", "fewest"]
Rank = tuple[int, int, Route]


@dataclass(frozen=True, slots=True)
class Walk:
    path: Route
    menus: tuple[Route, ...]
    won: bool
    # Optional identity of measured terminal fields. A file digest can change on every reset.
    measurement: str = ""


@dataclass(frozen=True, slots=True)
class Difference:
    path: Route
    first: int
    changes: int

    def rank(self, priority: Priority) -> Rank:
        if priority == "latest":
            return -self.first, self.changes, self.path
        if priority == "fewest":
            return self.changes, -self.first, self.path
        raise ValueError("Unknown recovery priority")


def compare(original: Route, path: Route) -> Difference:
    """The first change is fixed on a divergent prefix. Its edit count can only increase."""
    first = 0
    changes = 0
    for i, command in enumerate(path):
        if i >= len(original) or command != original[i]:
            first = first or i + 1
            changes += 1
    if not first:
        raise ValueError("Expected a different branch")
    return Difference(path, first, changes)


class Conflict(NamedTuple):
    prefix: Route
    kind: str


def check_walk(
    observation: Walk, known: dict[Route, Route], ends: dict[Route, tuple[bool, str]]
) -> Conflict | None:
    path = observation.path
    if not path or len(observation.menus) != len(path) or type(observation.won) is not bool:
        raise ValueError("Expected every menu and a terminal measurement")
    for i, raw in enumerate(observation.menus):
        if len(raw) != len(set(raw)) or path[i] not in raw:
            raise ValueError("Invalid control or repeated option")
        prefix = path[:i]
        if prefix in ends:
            return Conflict(prefix, "terminal_changed")
        if prefix in known and known[prefix] != tuple(sorted(raw)):
            return Conflict(prefix, "menu_changed")
    if path in known:
        return Conflict(path, "terminal_changed")
    if path in ends and ends[path] != (observation.won, observation.measurement):
        return Conflict(path, "outcome_changed")
    return None


class Search:
    """One fixed reset. No game identifier, outcome table, heuristic or policy is loaded."""

    def __init__(self, loss: Walk):
        if loss.won:
            raise ValueError("Begin from a failed run")
        self.original = loss.path
        self.known: dict[Route, Route] = {}
        self.ends: dict[Route, tuple[bool, str]] = {}
        self.open: dict[Route, Difference] = {}
        self.queues: dict[Priority, list[Rank]] = {"latest": [], "fewest": []}
        self.best: dict[Priority, Difference] = {}
        self.conflict: Conflict | None = None
        self.add(loss)

    def add(self, observation: Walk) -> None:
        """Duplicate runs add no evidence. A conflicting observation stops this experiment."""
        if self.conflict:
            raise ValueError("Recheck the reset before starting over")
        self.conflict = check_walk(observation, self.known, self.ends)
        path = observation.path
        if self.conflict or path in self.ends:
            return
        for i, menu in enumerate(observation.menus):
            prefix = path[:i]
            self.open.pop(path[: i + 1], None)
            if prefix in self.known:
                continue
            self.known[prefix] = tuple(sorted(menu))
            for command in menu:
                if command == path[i]:
                    continue
                edge = (*prefix, command)
                diff = compare(self.original, edge)
                self.open[edge] = diff
                for priority, heap in self.queues.items():
                    heappush(heap, diff.rank(priority))
        self.ends[path] = observation.won, observation.measurement
        if observation.won:
            prior = compare(self.original, path)
            # An unmatched trailing part of the original becomes an edit only at a terminal.
            candidate = Difference(
                path, prior.first, prior.changes + max(0, len(self.original) - len(path))
            )
            for priority in self.queues:
                best = self.best.get(priority)
                if best is None or candidate.rank(priority) < best.rank(priority):
                    self.best[priority] = candidate

    def frontier(self, priority: Priority) -> Difference | None:
        if self.conflict:
            raise ValueError("Inconsistent observations")
        heap = self.queues[priority]
        while heap and heap[0][-1] not in self.open:
            heappop(heap)
        return self.open[heap[0][-1]] if heap else None

    def proved(self, priority: Priority) -> bool:
        gap = self.frontier(priority)
        best = self.best.get(priority)
        return bool(best and (not gap or best.rank(priority)[0] <= gap.rank(priority)[0]))

    def next_move(self, priority: Priority) -> tuple[Route, Route] | None:
        """Force the prefix, then try the remaining original labels where still available."""
        gap = self.frontier(priority)
        if not gap or self.proved(priority):
            return None
        return gap.path, self.original[len(gap.path) :]

    def closed_count(self) -> int | None:
        """Number of distinct terminal receipts demonstrating the failed continuation."""
        if not self.proved("latest"):
            return None
        step = self.best["latest"].first
        prefix = self.original[:step]
        return sum(path[:step] == prefix for path in self.ends)
