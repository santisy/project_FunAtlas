"""Exact goal reachability under perfect recall of a player's visible history."""

import json
from collections import defaultdict
from dataclasses import dataclass
from hashlib import sha256

from .choice_tree import ChoiceStudy, Node, Route, Scenario
from .sources import Digest, Record


class Bounds(Record):
    """Treat all unexplored leaves as losses for the lower bound and wins for the upper."""

    lower: int
    upper: int


class Crossroads(Record):
    """At this reachable prefix, no one action preserves every demonstrated chance."""

    prefix: list[str]
    observed: list[str]
    options: dict[str, list[str]]
    ruled_out: dict[str, list[str]]
    wins: list[Route]


class Recovery(Record):
    """Reachability in one fixed scenario. Paths are replay witnesses with hindsight."""

    route: Route
    lost_opportunity: int | None
    winning_line: Route | None
    next_winning: list[str]
    next_unknown: list[str]
    next_losing: list[str]
    possible: Bounds


class Audit(Record):
    identity: Digest
    build: Digest | None
    scenarios: int
    nodes: int
    wins: int
    losses: int
    unknown: int
    hindsight: Bounds
    visible: Bounds
    visible_witnesses: list[Route]
    visibility_cost: Bounds
    conflict: Crossroads | None
    replay: Recovery | None
    guidance: str


@dataclass(frozen=True)
class _Reach:
    # A legal suffix to a demonstrated win and whether a win remains possible.
    witness: tuple[str, ...] | None
    possible: bool


def _reach(s: Scenario) -> list[_Reach]:
    answer = [_Reach(None, False)] * len(s.nodes)
    for idx in reversed(range(len(s.nodes))):
        node = s.nodes[idx]
        if node.outcome:
            answer[idx] = _Reach(() if node.outcome == "win" else None, node.outcome != "loss")
            continue
        paths = [(a, *w) for a, j in node.moves.items() if (w := answer[j].witness) is not None]
        answer[idx] = _Reach(
            min(paths, key=lambda p: (len(p), p)) if paths else None,
            any(answer[j].possible for j in node.moves.values()),
        )
    return answer


@dataclass(frozen=True)
class _State:
    scenario: Scenario
    at: int
    reaches: list[_Reach]

    @property
    def node(self) -> Node:
        return self.scenario.nodes[self.at]

    @property
    def reach(self) -> _Reach:
        return self.reaches[self.at]

    def step(self, action: str) -> "_State":
        return _State(self.scenario, self.node.moves[action], self.reaches)


def _recovery(root: _State, route: Route) -> Recovery:
    current = root
    rescue = None
    move = None
    for i, a in enumerate(route.moves, 1):
        nxt = current.step(a)
        path = current.reach.witness
        if path is not None and not nxt.reach.possible:
            move = i
            rescue = Route(scenario=route.scenario, moves=[*route.moves[: i - 1], *path])
        current = nxt
    options = {a: current.step(a).reach for a in sorted(current.node.moves)}
    return Recovery(
        route=route,
        lost_opportunity=move,
        winning_line=rescue,
        next_winning=[a for a, r in options.items() if r.witness is not None],
        next_unknown=[a for a, r in options.items() if r.possible and r.witness is None],
        next_losing=[a for a, r in options.items() if not r.possible],
        possible=Bounds(
            lower=int(current.reach.witness is not None), upper=int(current.reach.possible)
        ),
    )


def _conflict(
    rows: list[_State], prefix: tuple[str, ...], history: tuple[str, ...]
) -> Crossroads | None:
    live = [r for r in rows if r.reach.witness is not None]
    if len(live) < 2:
        return None
    moves = sorted(live[0].node.moves)
    failures = {a: [r.scenario.name for r in live if not r.step(a).reach.possible] for a in moves}
    if not all(failures.values()):
        return None
    choices = {
        a: [r.scenario.name for r in live if r.step(a).reach.witness is not None] for a in moves
    }
    wins = [
        Route(scenario=r.scenario.name, moves=[*prefix, *path])
        for r in live
        if (path := r.reach.witness) is not None
    ]
    return Crossroads(
        prefix=list(prefix), observed=list(history), options=choices, ruled_out=failures, wins=wins
    )


@dataclass(frozen=True)
class _Plan:
    wins: list[Route]
    upper: int


class _Policies:
    """Branch on observable feedback first. All indistinguishable scenarios must share an action."""

    conflict: Crossroads | None = None

    def solve(
        self, states: list[_State], prefix: tuple[str, ...] = (), history: tuple[str, ...] = ()
    ) -> _Plan:
        wins: list[Route] = []
        upper = 0
        groups: dict[tuple[str, tuple[str, ...]], list[_State]] = defaultdict(list)
        for state in states:
            node = state.node
            if node.seen is None:
                if node.outcome == "win":
                    wins.append(Route(scenario=state.scenario.name, moves=list(prefix)))
                upper += int(node.outcome != "loss")
            else:
                groups[node.seen, tuple(sorted(node.moves))].append(state)
        for (seen, actions), group in sorted(groups.items()):
            if len(group) == 1:
                # The player can identify this scenario using visible history alone.
                if (suffix := group[0].reach.witness) is not None:
                    wins.append(Route(scenario=group[0].scenario.name, moves=[*prefix, *suffix]))
                upper += int(group[0].reach.possible)
                continue
            observed = (*history, seen)
            if self.conflict is None or len(prefix) < len(self.conflict.prefix):
                witness = _conflict(group, prefix, observed)
                if witness:
                    self.conflict = witness
            results = [
                self.solve([r.step(action) for r in group], (*prefix, action), observed)
                for action in actions
            ]
            wins.extend(max(results, key=lambda p: len(p.wins)).wins)
            upper += max(x.upper for x in results)
        return _Plan(wins, upper)


def inspect(study: ChoiceStudy) -> Audit:
    """Optimize the number of supplied scenarios won. There is no sampled play or likelihood."""
    # Pydantic frozen models can still contain mutable lists or dictionaries.
    study = ChoiceStudy.model_validate(study.model_dump())
    body = json.dumps(study.model_dump(), sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    digest = sha256(b"choice-audit/1\0" + body.encode()).hexdigest()
    roots = [_State(s, 0, _reach(s)) for s in study.scenarios]
    leaves = [n.outcome for s in study.scenarios for n in s.nodes if n.outcome]
    perfect = Bounds(
        lower=sum(r.reach.witness is not None for r in roots),
        upper=sum(r.reach.possible for r in roots),
    )
    search = _Policies()
    plan = search.solve(roots)
    visible = Bounds(lower=len(plan.wins), upper=plan.upper)
    cost = Bounds(
        lower=max(0, perfect.lower - visible.upper),
        upper=max(0, perfect.upper - max(1, visible.lower)),
    )
    replay = None
    if route := study.follow:
        root = next(s for s in roots if s.scenario.name == route.scenario)
        replay = _recovery(root, route)
    return Audit(
        identity=digest,
        build=study.build,
        scenarios=len(roots),
        nodes=sum(len(s.nodes) for s in study.scenarios),
        wins=leaves.count("win"),
        losses=leaves.count("loss"),
        unknown=leaves.count("unknown"),
        hindsight=perfect,
        visible=visible,
        visible_witnesses=plan.wins,
        visibility_cost=cost,
        conflict=search.conflict,
        replay=replay,
        guidance="Counts are conditional on the submitted trees and complete menus. Terminal paths are not probabilities. "
        "Hindsight permits a different plan for every scenario. Visible maximizes the scenarios won by one policy using the full history of observation tokens and legal move names. "
        "Unknown leaves may win or lose. A conflict can occur on an avoidable route. A replay rescue assumes hindsight. "
        "Validate tree coverage, observations and build separately. No player skill, causal effect or enjoyment is inferred.",
    )
