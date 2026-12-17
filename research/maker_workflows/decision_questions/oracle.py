"""Independent exhaustive diagnostic solver using explicit outcomes and unused probes."""

from __future__ import annotations

from functools import cache
from itertools import combinations


def compatible(plan, group):
    options = [set(plan.scenarios[k].acceptable) for k in group]
    return set.intersection(*options) if options else set()


def groups(plan, probe, group):
    table = plan.probes[probe].possible
    labels = set().union(*(table[k] for k in group))
    return {out: tuple(k for k in group if out in table[k]) for out in sorted(labels)}


def exhaustive(plan):
    """Remove each attempted probe even if an observation can leave the set unchanged."""

    @cache
    def visit(alive, tests):
        if compatible(plan, alive):
            return (0, 0, "")
        options = []
        for k in tests:
            rest = tuple(n for n in tests if n != k)
            branches = groups(plan, k, alive)
            paths = [visit(cases, rest) for cases in branches.values()]
            if all(paths):
                cost = plan.probes[k].cost
                options.append((cost + max(t[0] for t in paths), cost, k))
        return min(options, default=None)

    answer = visit(tuple(sorted(plan.scenarios)), tuple(sorted(plan.probes)))
    visit.cache_clear()
    return answer


def nonadaptive(plan):
    """Enumerate every fixed set of tests paid in full on every outcome."""
    probes = sorted(plan.probes)
    alive = tuple(sorted(plan.scenarios))
    if compatible(plan, alive):
        return 0
    best = None
    for count in range(1, len(probes) + 1):
        for subset in combinations(probes, count):
            price = sum(plan.probes[k].cost for k in subset)
            if best is not None and price >= best:
                continue
            possible = {alive}
            for k in subset:
                possible = {
                    next_world
                    for group in possible
                    for next_world in groups(plan, k, group).values()
                    if not compatible(plan, next_world)
                }
                if not possible:
                    best = price
                    break
    return best


def by_elimination(plan, method):
    """Either resolve all applicable hypotheses or stop on a decision, using a simple greedy rule."""

    @cache
    def cost(alive):
        if len(alive) == 1 or (method != "identity" and compatible(plan, alive)):
            return 0
        choices = []
        for k, probe in plan.probes.items():
            branches = groups(plan, k, alive)
            sizes = [len(b) for b in branches.values()]
            reduction = len(alive) - max(sizes)
            if reduction <= 0:
                continue
            score = reduction / probe.cost if method == "cost" else reduction
            choices.append((-score, probe.cost, k))
        if not choices:
            return None
        _, price, key = min(choices)
        tails = [cost(remaining) for remaining in groups(plan, key, alive).values()]
        return None if None in tails else price + max(tails)

    answer = cost(tuple(sorted(plan.scenarios)))
    cost.cache_clear()
    return answer


def verify_witness(plan, names):
    if not names or compatible(plan, names):
        return False
    return all(
        any(set(branch) == set(names) for branch in groups(plan, key, names).values())
        for key in plan.probes
    )
