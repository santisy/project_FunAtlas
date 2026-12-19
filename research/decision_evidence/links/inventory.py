"""Freeze all rankings, then render two unranked worksheets for the same reader."""

from __future__ import annotations

import argparse
import re
from collections import defaultdict
from contextlib import closing
from pathlib import Path

import numpy as np

from ..common import HERE, REVISION, WORK, check, digest, fingerprint, read, save, sort_key
from ..lab.library import Released
from ..transfer.search import fuse

ROOT = WORK / "links"
SRC = Path(__file__).parent
PLAN = SRC / "plan.md"
FIRST = SRC / "first.tsv"
SECOND = SRC / "second.tsv"
ORDERS = ROOT / "orders.json"
PANEL = ROOT / "games.json"
PAIRS = ROOT / "pairs.json"
PUBLIC = HERE / "evidence"
METHODS = ("fixed", "bm25", "query", "hybrid", "passage")


def inventory(book):
    apps = defaultdict(lambda: dict(rule=[], player=[]))
    for k in sorted(book.allowed):
        r = book.docs[k]
        if r["role"] != "developer":
            apps[r["app"]][r["role"]].append(k)
    used = {app: v for app, v in apps.items() if v["rule"] and v["player"]}
    sheets = []
    for app in sorted(used, key=lambda a: sort_key("link-game", a)):
        v = used[app]
        game = dict(app=app, genre=book.docs[v["rule"][0]]["genre"])
        for field in ("rule", "player"):
            keys = sorted(v[field], key=lambda k: sort_key("link-" + field, k))
            game[field] = {str(i): dict(k=k, t=book.docs[k]["text"]) for i, k in enumerate(keys, 1)}
        sheets.append(game)
    counts = tuple(sum(len(g[f]) for g in sheets) for f in ("rule", "player"))
    pairs = sum(len(g["rule"]) * len(g["player"]) for g in sheets)
    check((len(sheets), *counts, pairs) == (181, 413, 1678, 4091), "Check the title census")
    return sheets


def ranks(book, games):
    view = book.view
    ix = dict(zip(view.keys, view.matrix, strict=True))
    result = {}
    for game in games:
        accounts = {r["k"] for r in game["player"].values()}
        for row in game["rule"].values():
            key = row["k"]
            lanes = view.rank(row["t"], np.asarray(book.encoder.query(row["t"]), dtype=np.float64))
            dense = [k for k in lanes.dense if k in accounts]
            lex = [k for k in lanes.lexical if k in accounts]
            both = fuse(lex, dense)
            cosine = sorted(accounts, key=lambda k: (-round(float(np.dot(ix[k], ix[key])), 7), k))
            baseline = sorted(accounts, key=lambda k: sort_key("link-control", [key, k]))
            result[key] = dict(fixed=baseline, bm25=lex, query=dense, hybrid=both, passage=cosine)
    return result


def lock():
    save(
        ROOT / "reading.json",
        dict(edition=REVISION, plan=fingerprint(PLAN), inventory=fingerprint(SRC / "inventory.py")),
    )
    with closing(Released(hybrid=True)) as book:
        games = inventory(book)
        save(PANEL, games)
        orders = ranks(book, games)
        save(ORDERS, orders)
        save(
            ROOT / "before.json",
            dict(
                games=digest(games),
                orders=digest(orders),
                version=fingerprint(ROOT / "reading.json"),
            ),
        )
        print("Title worksheets and rankings frozen", len(games), len(orders))


def labels_one(games):
    lines = FIRST.read_text(encoding="utf8").strip().splitlines()
    check(len(lines) == len(games), "Complete every title first")
    votes = {}
    for i, (line, game) in enumerate(zip(lines, games, strict=True), 1):
        slot, marks = line.split("\t")
        check(i == int(slot), "Wrong title number")
        if marks == "-":
            continue
        for mark in marks.split(" "):
            m = re.fullmatch(r"(\d+)\.([ARQ])([1-9]\d*(?:,[1-9]\d*)*)", mark)
            check(bool(m), "Bad mark at " + slot)
            for n in m[3].split(","):
                pair = (game["rule"][m[1]]["k"], game["player"][n]["k"])
                check(pair not in votes, "Repeated mark at " + slot)
                votes[pair] = m[2]
    return votes


def second_panel(games, marked):
    rows = []
    for game in games:
        cand = {
            (r["k"], p["k"]): [r["t"], p["t"]]
            for r in game["rule"].values()
            for p in game["player"].values()
        }
        selected = cand.keys() & marked.keys()
        others = sorted(cand.keys() - selected, key=lambda k: sort_key("link-contrast", k))
        for key in selected.union(others[: max(1, len(selected))]):
            rows.append(dict(pair=key, display=cand[key]))
    return sorted(rows, key=lambda item: sort_key("link-alone", item["pair"]))


def prepare_second():
    games = read(PANEL)
    votes = labels_one(games)
    pairs = second_panel(games, votes)
    save(PAIRS, pairs)
    save(ROOT / "after-one.json", dict(first=fingerprint(FIRST), pairs=digest(pairs)))
    print("Isolated pairs", len(pairs))


def labels_two(rows):
    lines = SECOND.read_text(encoding="utf8").strip().splitlines()
    check(len(lines) == len(rows), "Complete every isolated pair first")
    votes = {}
    for i, (line, row) in enumerate(zip(lines, rows, strict=True), 1):
        slot, vote = line.split("\t")
        check(i == int(slot) and vote in ("-", "A", "R", "Q"), "Wrong second code")
        votes[tuple(row["pair"])] = vote
    return votes


def show(path, start, end):
    for i, game in enumerate(read(path)[start - 1 : end], start):
        if path == PAIRS:
            print(str(i), *game["display"], sep=" | ")
        else:
            print("Game", i)
            for f, tag in (("rule", "R"), ("player", "")):
                for k in sorted(game[f], key=int):
                    print(tag + k, game[f][k]["t"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("step", choices=("freeze", "titles", "prepare", "pairs"))
    p.add_argument("span", nargs="*", type=int)
    a = p.parse_args()
    if a.step == "freeze":
        lock()
    elif a.step == "prepare":
        prepare_second()
    elif len(a.span) == 2:
        show(PANEL if a.step == "titles" else PAIRS, *a.span)
    else:
        p.error("Use a start and end number")
