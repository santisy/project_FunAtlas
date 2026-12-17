"""Generated project histories and an independent forward propagation oracle."""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass
from random import Random

RULES = tuple(f"rule-{i}" for i in range(7))
FEEDBACK = tuple(f"local-{i}" for i in range(4))
PLANS = tuple(f"proposal-{i}" for i in range(12))


@dataclass
class Example:
    graph: dict[str, list[str]]
    edits: list[dict[str, str]]


def generate(index: int) -> Example:
    rng = Random(77_399 + index * 701)
    graph = {}
    for plan in PLANS:
        rules = rng.sample(RULES, rng.choice([2, 3]))
        reports = rng.sample(FEEDBACK, rng.randrange(3))
        prior = rng.sample(list(graph), rng.randrange(min(len(graph), 2) + 1))
        graph[plan] = rules + reports + prior
    edits = []
    pending = set()
    for i in range(8):
        name = rng.choice(RULES + FEEDBACK)
        if name not in pending and rng.random() < 0.33:
            edits.append(
                dict(
                    kind=rng.choice(["challenge", "withdraw"]),
                    name=name,
                    reason=f"Unconfirmed on revision {i}.",
                )
            )
            pending.add(name)
        else:
            pending.discard(name)
            edits.append(fact(name, i + 1))
    return Example(graph, edits)


def fact(name: str, revision: int) -> dict[str, str]:
    if name in RULES:
        return dict(kind="rule", name=name, text=f"Constraint {name} version {revision}.")
    return dict(
        kind="feedback", name=name, origin="maker", text=f"Observation {name} version {revision}."
    )


def descendants(graph, changes, *, direct=False):
    # Traverse forward from an event without storing, comparing or even reading stamps.
    edges = defaultdict(set)
    for child, parents in graph.items():
        for p in parents:
            edges[p].add(child)
    queue = deque(changes)
    result = set()
    while queue:
        node = queue.popleft()
        for p in edges[node] - result:
            result.add(p)
            if not direct:
                queue.append(p)
    return result


def declarations(graph, condition):
    for name, parents in graph.items():
        visible = parents[:]
        if condition in ("drop_rule", "all"):
            visible.remove(next(r for r in visible if r in RULES))
        elif condition == "drop_report":
            visible = [i for i in visible if i not in FEEDBACK]
        elif condition == "extra":
            visible.append(next(r for r in RULES if r not in visible))
        yield dict(
            kind="proposal",
            name=name,
            edit=f"Change for {name}.",
            prediction="A testable prediction.",
            risk="A competing effect.",
            test="A comparison.",
            requires=visible,
            rules="all" if condition == "all" else "named",
        )
