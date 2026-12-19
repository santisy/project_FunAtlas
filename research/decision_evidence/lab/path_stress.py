"""Falsify path findings on partial trees with a separate flat enumerator."""

from __future__ import annotations

from collections import Counter
from random import Random

from ..common import WORK, check, digest, save
from .paths import Paths, analyze, graph, solve

SEED = 791312
GOAL = dict(field="score", op="ge", value=dict(value=4, unit="stars"))
REVISION = "b" * 64


def draw(rng):
    """First draw the complete world, then hide menus, scores or observations."""
    horizon = rng.randint(1, 5)
    pending = [()]
    full, hidden, menu, known = {}, set(), set(), {}
    while pending:
        p = pending.pop()
        final = len(p) == horizon or (p and rng.random() < 0.30)
        count = 0 if final else rng.randint(1, 4)
        children = [f"move-{j}" for j in range(count)]
        pending.extend((*p, k) for k in children)
        value = rng.randrange(9)
        full[p] = (children, value)
        if p and (p[:-1] in hidden or rng.random() < 0.13):
            hidden.add(p)
            continue
        if rng.random() < 0.1:
            menu.add(p)
        score = dict(value=value, unit="stars")
        if rng.random() < 0.12:
            score["unit"] = "seconds"
        known[p] = (None if p in menu else children, None if rng.random() < 0.14 else score)
    request = Paths(
        revision=REVISION,
        origin="hypothetical",
        goal=GOAL,
        signal=dict(field="score", unit="stars", prefer=rng.choice(["larger", "smaller"])),
        positions=[
            dict(path=list(p), actions=acts, state={"score": score} if score else {})
            for p, (acts, score) in known.items()
        ],
    )
    return request, known, full


def enumerate_all(request, known, full, stats):
    nodes, choices = graph(request.positions)
    totals = solve(request.goal, nodes, choices)
    report = analyze(request, REVISION)
    stats["trees"] += 1
    expected = {}
    for prefix in known:
        successful, failed, absent = [], [], []
        for key, (menu, measure) in known.items():
            if key[: len(prefix)] != prefix:
                continue
            if menu is None:
                absent.append(key)
            elif menu:
                absent.extend((*key, a) for a in menu if (*key, a) not in known)
            elif measure is None or measure["unit"] != "stars":
                absent.append(key)
            elif measure["value"] >= 4:
                successful.append(key)
            else:
                failed.append(key)
        want = "reachable" if successful else "unknown" if absent else "closed"
        expected[prefix] = want
        stats[want] += 1
        got = totals[prefix]
        check(got.status == want, "Type mismatch")
        check(
            (got.reached, got.missed, got.gaps) == tuple(map(len, (successful, failed, absent))),
            "Wrong total",
        )
        for actual, group in [(got.witness, successful), (got.next_check, absent)]:
            first = min(group, key=lambda v: (len(v), v), default=None)
            check(actual == (list(first) if first is not None else None), "Unstable witness")
        if got.status == "closed":
            check(
                not any(
                    key[: len(prefix)] == prefix and not actions and score >= 4
                    for key, (actions, score) in full.items()
                ),
                "A hidden win was incorrectly eliminated",
            )
    stats["prefixes"] += len(known)
    stats["underlying"] += len(full)
    blocked = ranked = sole = tied = 0
    for p, (options, _) in known.items():
        kids = [q for q in known if q and q[:-1] == p]
        dead = [k for k in kids if expected[k] == "closed" and expected[p] == "reachable"]
        blocked += bool(dead)
        if not options or len(options) != len(kids) or len(kids) < 2:
            continue
        if any(not known[k][1] or known[k][1]["unit"] != "stars" for k in kids):
            continue
        ranked += 1
        scores = {k: known[k][1]["value"] for k in kids}
        ordered = sorted(scores.values(), reverse=request.signal.prefer == "larger")
        if any(scores[k] == ordered[0] for k in dead):
            sole += ordered[0] != ordered[1]
            tied += ordered[0] == ordered[1]
    check(
        (blocked, ranked, sole, tied)
        == (
            report.decisions_with_loss,
            report.ranked_decisions,
            report.unique_best_closes,
            report.tied_best_includes_closed,
        ),
        "Decision mismatch",
    )
    stats.update(dict(mixed=blocked, ranked=ranked, sole=sole, ties=tied))
    return report.receipt


def stress(n=1000):
    rng = Random(SEED)
    stats = Counter()
    receipts = [enumerate_all(*draw(rng), stats) for _ in range(n)]
    return dict(seed=SEED, counts=dict(stats), receipts=digest(receipts))


if __name__ == "__main__":
    results = stress()
    print(results)
    save(WORK / "lab/path-stress.json", results)
