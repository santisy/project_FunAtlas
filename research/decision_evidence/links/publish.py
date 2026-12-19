"""Bind labels to game, role and public record keys without publishing the worksheets."""

from __future__ import annotations

from ..common import REVISION, check, digest, fingerprint, read, save
from . import inventory as index
from .tabulate import stats


def build():
    games = read(index.PANEL)
    pairs = read(index.PAIRS)
    orders = read(index.ORDERS)
    first, second = index.labels_one(games), index.labels_two(pairs)
    check(digest(index.second_panel(games, first)) == digest(pairs), "Order changed")
    slots = {tuple(r["pair"]): i for i, r in enumerate(pairs, 1)}
    table = {}
    for title, g in enumerate(games, 1):
        accounts = {r["k"]: k for k, r in g["player"].items()}
        for j, r in g["rule"].items():
            key = r["k"]
            cells = {p: first.get((key, p), "-") + second.get((key, p), "?") for p in accounts}
            table[key] = dict(
                title=title,
                app=g["app"],
                genre=g["genre"],
                row=int(j),
                col=accounts,
                codes=cells,
                isolated={p: slots[key, p] for p in accounts if (key, p) in slots},
                order=orders[key],
            )
    summary = stats(table)
    save(index.PUBLIC / "link-grades.json", table)
    save(index.PUBLIC / "links.json", summary)
    save(
        index.PUBLIC / "link-locks.json",
        dict(
            edition=REVISION,
            before=read(index.ROOT / "before.json"),
            first_pass=read(index.ROOT / "after-one.json"),
            method=read(index.ROOT / "reading.json"),
            summaries=digest(summary),
            sheets=digest(table),
            second=fingerprint(index.SECOND),
            tabulation=fingerprint(index.SRC / "tabulate.py"),
            plan=fingerprint(index.PLAN),
        ),
    )
    return summary


if __name__ == "__main__":
    print(build())
