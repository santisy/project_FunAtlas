"""Search deterministic policies that depend only on a bounded visible history."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Annotated

from pydantic import Field

from .choice_audit import Bounds, inspect
from .choice_tree import DEPTH, ChoiceStudy, Route, Scenario
from .sources import Digest, Record

Recall = Annotated[int, Field(strict=True, ge=0, le=DEPTH)]
_LIMIT = 2048
# Current frame uses an empty move. A real action name cannot be empty.
Frame = tuple[str, tuple[str, ...], str]
Signal = tuple[Frame, ...]


class Divergence(Record):
    """Selected winning routes need different actions in indistinguishable situations."""

    seen: str
    menu: list[str]
    first: Route
    first_step: int
    second: Route
    second_step: int


class SearchReport(Record):
    achieved: int
    ceiling: int
    explored: int
    solved: bool
    routes: list[Route]


class MemoryReport(Record):
    study: Digest
    previous: Recall
    scenarios: int
    nodes: int
    unknown: int
    hindsight: Bounds
    full_history: Bounds
    restricted: Bounds
    cost_of_forgetting: Bounds
    demonstrated: SearchReport
    optimistic: SearchReport | None
    example: Divergence | None
    guidance: str


@dataclass(frozen=True)
class _Line:
    outcome: str
    route: Route
    decisions: tuple[tuple[int, str], ...]


@dataclass(frozen=True)
class _Lines:
    paths: list[_Line]
    signals: list[Signal]
    repeated: Divergence | None


def _example(signals: list[Signal], key: int, a: _Line, i: int, b: _Line, j: int) -> Divergence:
    seen, menu, _ = signals[key][-1]
    return Divergence(
        seen=seen,
        menu=list(menu),
        first=a.route,
        first_step=i + 1,
        second=b.route,
        second_step=j + 1,
    )


def _compile(study: ChoiceStudy, previous: int) -> _Lines:
    identifiers: dict[Signal, int] = {}
    signals: list[Signal] = []
    paths: list[_Line] = []
    repeated = None

    def visit(
        game: Scenario, at: int, history: Signal, requirements: tuple[tuple[int, str], ...]
    ) -> None:
        nonlocal repeated
        node = game.nodes[at]
        if node.seen is not None:
            possible = tuple(sorted(node.moves))
            visible = (*history, (node.seen, possible, ""))
            if visible not in identifiers:
                identifiers[visible] = len(signals)
                signals.append(visible)
            code = identifiers[visible]
            for move in possible:
                frame = (node.seen, possible, move)
                prior = (*history, frame)[-previous:] if previous else ()
                visit(game, node.moves[move], prior, (*requirements, (code, move)))
        elif node.outcome in ("win", "unknown"):
            line = _Line(
                node.outcome,
                Route(scenario=game.name, moves=[m for _, m in requirements]),
                requirements,
            )
            demands: dict[int, int] = {}
            for j, (code, move) in enumerate(requirements):
                i = demands.setdefault(code, j)
                if requirements[i][1] != move:
                    if repeated is None and node.outcome == "win":
                        repeated = _example(signals, code, line, i, line, j)
                    return
            paths.append(line)

    for game in sorted(study.scenarios, key=lambda g: g.name):
        visit(game, 0, (), ())
    return _Lines(paths, signals, repeated)


def _first(bits: int) -> int:
    return (bits & -bits).bit_length() - 1


class _Planner:
    """A compatible set of winning paths defines a policy on all of its visited signals."""

    def __init__(self, lines: _Lines, *, allow_unknown: bool):
        self.signals = lines.signals
        self.paths = [r for r in lines.paths if allow_unknown or r.outcome == "win"]
        self.example = lines.repeated if not allow_unknown else None
        groups: dict[str, int] = defaultdict(int)
        self.actions: list[dict[str, int]] = [{} for _ in lines.signals]
        for i, path in enumerate(self.paths):
            bit = 1 << i
            groups[path.route.scenario] |= bit
            for key, move in path.decisions:
                table = self.actions[key]
                table[move] = table.get(move, 0) | bit
        self.groups = list(groups.values())
        self.required = [sum(moves.values()) for moves in self.actions]
        # Each bit appears at most once at each signal. A repeated conflicting move was rejected.
        self.bans: list[int] = []
        for line in self.paths:
            mask = 0
            for key, move in line.decisions:
                mask |= self.required[key] ^ self.actions[key][move]
            self.bans.append(mask)

    def _greedy(self, live: int, groups: list[int]) -> tuple[list[int], int | None]:
        """Find feasible witnesses and one disagreement to branch on if a scenario was lost."""
        chosen: list[int] = []
        split = None
        available = live
        for pool in sorted(groups, key=int.bit_count):
            valid = pool & available
            if valid:
                at = _first(valid)
                chosen.append(at)
                available &= ~self.bans[at]
            elif split is None:
                # This path belongs to a different scenario and conflicts with a chosen path.
                missing = _first(pool)
                rival = next(j for j in chosen if self.bans[j] & (1 << missing))
                a, b = self.paths[missing], self.paths[rival]
                prior = {key: (j, move) for j, (key, move) in enumerate(b.decisions)}
                for i, (key, move) in enumerate(a.decisions):
                    if key in prior and prior[key][1] != move:
                        split = key
                        if self.example is None:
                            self.example = _example(self.signals, key, a, i, b, prior[key][0])
                        break
        return chosen, split

    def solve(self, cap: int, budget: int) -> SearchReport:
        """Seek a maximum. Open search branches keep their upper bound on early exit."""
        best: list[int] = []
        todo = [((1 << len(self.paths)) - 1, cap)]
        explored = 0
        while todo and explored < budget:
            live, upper = todo.pop()
            if upper <= len(best):
                continue
            groups = [pool & live for pool in self.groups if pool & live]
            upper = min(upper, len(groups))
            if upper <= len(best):
                continue
            explored += 1
            greedy, key = self._greedy(live, groups)
            if len(greedy) > len(best):
                best = greedy
            if upper <= len(best):
                continue
            if key is None:
                raise RuntimeError("Lost an unopposed scenario")
            free = live & ~self.required[key]
            # Every solution that uses this signal agrees on a single action. Solutions
            # that never visit it are included in every child. At least two choices conflict.
            children = [free | (v & live) for v in self.actions[key].values() if v & live]
            if len(children) < 2:
                raise RuntimeError("A branch needs two feasible actions")
            todo.extend((child, upper) for child in sorted(children, key=int.bit_count))
        achieved = len(best)
        ceiling = max([achieved, *(bound for _, bound in todo)])
        return SearchReport(
            achieved=achieved,
            ceiling=ceiling,
            explored=explored,
            solved=achieved == ceiling,
            routes=[self.paths[i].route for i in best],
        )


def bounded(study: ChoiceStudy, previous: int = 0, *, budget: int = _LIMIT) -> MemoryReport:
    """Include the current observation and menu, plus up to previous completed decisions."""
    if type(previous) is not int or not 0 <= previous <= DEPTH:
        raise ValueError("Use zero to 32 previous decisions.")
    if type(budget) is not int or not 1 <= budget <= _LIMIT:
        raise ValueError("Unexpected search budget.")
    study = ChoiceStudy.model_validate(study.model_dump())
    reference = inspect(study)
    lines = _compile(study, previous)
    search = _Planner(lines, allow_unknown=False)
    known = search.solve(reference.visible.lower, budget)
    optimistic = None
    upper = known.ceiling
    if reference.unknown:
        optimistic = _Planner(lines, allow_unknown=True).solve(reference.visible.upper, budget)
        upper = optimistic.ceiling
    if known.achieved > upper or upper > reference.visible.upper:
        raise RuntimeError("Inconsistent policy bounds")
    loss = Bounds(
        lower=max(0, reference.visible.lower - upper),
        upper=max(0, reference.visible.upper - known.achieved),
    )
    return MemoryReport(
        study=reference.identity,
        previous=previous,
        scenarios=reference.scenarios,
        nodes=reference.nodes,
        unknown=reference.unknown,
        hindsight=reference.hindsight,
        full_history=reference.visible,
        restricted=Bounds(lower=known.achieved, upper=upper),
        cost_of_forgetting=loss,
        demonstrated=known,
        optimistic=optimistic,
        example=search.example,
        guidance=(
            "Maximize the count of submitted scenarios won by one deterministic policy. At each "
            "step it sees the current token and menu and up to previous completed observations, "
            "menus and actions. No hidden clock, scenario name or randomness. Signal equality is "
            "literal. Only demonstrated routes are wins. Optimistic routes may hit an unknown leaf. "
            "If search stops early, use the reported bounds. An example shows incompatible routes "
            "at one-based steps, possibly avoidable. It does not prove a necessary loss. "
            "Counts say nothing about player memory, difficulty, frequency or enjoyment."
        ),
    )
