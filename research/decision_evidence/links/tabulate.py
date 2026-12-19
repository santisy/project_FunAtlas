"""Offline overlap and first-return calculations using only unranked marks and fixed orders."""

from __future__ import annotations

from collections import Counter
from math import comb, fsum

from .. import metrics

METHODS = ("fixed", "bm25", "query", "hybrid", "passage")
COMPARISONS = ("query", "hybrid", "passage")


def accept(pair, scope):
    codes = "A" if scope == "strict" else "AR"
    return all(mark in codes for mark in pair)


def validate(table):
    seen = set()
    player_apps = {}
    game_order = {}
    isolated = set()
    for rule, row in table.items():
        order = row["order"]
        candidates = row["codes"]
        if set(order) != set(METHODS) or not candidates:
            raise ValueError("Invalid candidate universe")
        for k, idx in order.items():
            unique = set(idx)
            if (
                len(unique) != len(idx)
                or not unique <= candidates.keys()
                or (k != "bm25" and unique != candidates.keys())
            ):
                raise ValueError("Malformed method ranking")
        app = row["app"]
        inventory = (row["title"], row["genre"], sorted(candidates))
        if game_order.setdefault(app, inventory) != inventory:
            raise ValueError("Players do not cover the same title")
        for k, marks in candidates.items():
            if (
                len(marks) != 2
                or marks[0] not in "ARQ-"
                or marks[1] not in "ARQ-?"
                or (marks[0] != "-" and marks[1] == "?")
            ):
                raise ValueError("Incomplete or invalid reading")
            if player_apps.setdefault(k, app) != app:
                raise ValueError("A player note cannot identify two titles")
            number = row["isolated"].get(k)
            if bool(number) != (marks[1] != "?") or (number and number in isolated):
                raise ValueError("Wrong second slot")
            if number:
                isolated.add(number)
            seen.add((rule, k))
    if isolated != set(range(1, len(isolated) + 1)) or set(table) & player_apps.keys():
        raise ValueError("Invalid role or isolation sheet")
    if (len(game_order), len(table), len(player_apps), len(seen)) != (181, 413, 1678, 4091):
        raise ValueError("Lost a title, role or pair")


def hits(row, method, cutoff):
    return any(p in row["admit"] for p in row["order"][method][:cutoff])


def expected(row, cutoff):
    total = len(row["codes"])
    size = min(total, cutoff)
    marked = len(row["admit"])
    return 1 - comb(total - marked, size) / comb(total, size)


def describe(rows):
    return dict(
        games=len({r["app"] for r in rows}),
        rules=len(rows),
        with_match=sum(bool(r["admit"]) for r in rows),
        expected={str(k): round(fsum(expected(r, k) for r in rows), 6) for k in (1, 3)},
        methods={
            m: dict(
                hits=sum(hits(r, m, 1) for r in rows),
                misses=sum(bool(r["order"][m]) and not hits(r, m, 1) for r in rows),
                abstain=sum(not r["order"][m] for r in rows),
                top3=sum(hits(r, m, 3) for r in rows),
                entries=sum(len(r["order"][m][:3]) for r in rows),
            )
            for m in METHODS
        },
    )


def paired(rows):
    out = {}
    for m in COMPARISONS:
        delta = [
            dict(title=r["app"], delta=int(hits(r, m, 1)) - int(hits(r, "bm25", 1))) for r in rows
        ]
        counts = Counter(r["delta"] for r in delta)
        out[m] = dict(
            gains=counts[1],
            losses=counts[-1],
            unchanged=counts[0],
            net=(counts[1] - counts[-1]) / len(rows),
            interval=metrics.cluster_interval(delta, "title"),
            sign=metrics.sign_test(counts[1], counts[-1]),
        )
    for m, v in metrics.holm({m: r["sign"] for m, r in out.items()}).items():
        out[m]["adjusted"] = v
    return out


def stats(table):
    validate(table)
    votes = Counter(code for row in table.values() for code in row["codes"].values())
    summary = dict(cells=dict(votes), isolated=sum(v for k, v in votes.items() if k[-1] != "?"))
    for scope in ("strict", "broad"):
        rows = [
            dict(row, admit={p for p, z in row["codes"].items() if accept(z, scope)})
            for _, row in sorted(table.items())
        ]
        matched = [r for r in rows if r["admit"]]
        choice = [r for r in rows if len(r["codes"]) >= 2]
        section = dict(
            pairs=sum(len(r["admit"]) for r in rows),
            players=len(set().union(*(r["admit"] for r in rows))),
            all=describe(rows),
            choices=describe(choice),
            matched=describe(matched),
            genres={
                g: dict(
                    rules=sum(r["genre"] == g for r in rows),
                    titles=len({r["app"] for r in rows if r["genre"] == g}),
                    supported=sum(r["genre"] == g for r in matched),
                    games=len({r["app"] for r in matched if r["genre"] == g}),
                    pairs=sum(len(r["admit"]) for r in matched if r["genre"] == g),
                )
                for g in sorted({r["genre"] for r in rows})
            },
        )
        if scope == "strict":
            section["contrasts"] = paired(choice)
        summary[scope] = section
    return summary
