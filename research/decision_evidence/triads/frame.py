"""Freeze every same-title candidate and three views before showing anonymous statements."""

from __future__ import annotations

import argparse
import re
from collections import Counter
from contextlib import closing
from string import ascii_uppercase

from funatlas.studio.statement_search import expression

from ..common import HERE, WORK, check, digest, fingerprint, read, save, sort_key
from ..lab.library import Inspect, Released
from ..lab.linked import validate
from ..secondary import file_hash

SRC = HERE / "triads"
OUT = HERE / "evidence"
TEMP = WORK / "triads"
BASE = OUT / "connections.json"
CHANGES = OUT / "triad-changes.json"
FIRST = ("rule", "player")


def terms(text):
    return sorted(set(re.findall(r'"([^"]+)"', expression([text]))))


def raw(book, pack):
    pairs = validate(book, pack)
    apps = {c["app"] for c in pack["cards"].values()}
    all_keys = {k for k, r in book.docs.items() if r["role"] == "developer" and r["app"] in apps}
    offered = book.available()
    selected = sorted(all_keys & offered)
    return dict(
        links=digest(pack),
        eligible={k: book.open(Inspect(key=k), offered).model_dump() for k in selected},
        screened=sorted(all_keys - offered),
        words={p.receipt: terms(p.operation) for p in pairs},
        terms={k: terms(book.docs[k]["text"]) for k in selected},
    )


def grouped(tuples, side):
    def ordering(kind, items):
        return sorted(set(items), key=lambda x: sort_key(f"triad-{side}-{kind}", x))

    result = {}
    titles = ordering("title", [x["app"] for x in tuples])
    for index, app in enumerate(titles, 1):
        current = [x for x in tuples if x["app"] == app]
        left = ordering("left", [x[side] for x in current])
        right = ordering("right", [x["change"] for x in current])
        check(len(left) <= 26, "Oversized worksheet")
        result[str(index)] = dict(
            left={ascii_uppercase[i]: k for i, k in enumerate(left)},
            right={str(i): k for i, k in enumerate(right, 1)},
        )
    return result


def combinations(pack, changes):
    return [
        dict(
            app=p["app"], rule=pair["rule"], player=pair["player"], joint=pair["receipt"], change=k
        )
        for pair in pack["links"]
        for k, p in changes["eligible"].items()
        if p["app"] == pack["cards"][pair["rule"]]["app"]
    ]


def groups(side):
    return grouped(combinations(read(BASE), read(CHANGES)), side)


def before():
    with closing(Released()) as book:
        pack = read(BASE)
        save(CHANGES, raw(book, pack))
    frame = combinations(pack, read(CHANGES))
    check(len(frame) == 331 and len({s["app"] for s in frame}) == 23, "Different frame")
    save(
        SRC / "lock.json",
        dict(
            plan=fingerprint(SRC / "plan.md"),
            code=fingerprint(SRC / "frame.py"),
            inputs=[fingerprint(p) for p in (BASE, CHANGES)],
            groups={s: digest(grouped(frame, s)) for s in (*FIRST, "joint")},
        ),
    )
    print(len(frame), {s: len({(p[s], p["change"]) for p in frame}) for s in (*FIRST, "joint")})
    print("Updates", len(read(CHANGES)["eligible"]), "screened", len(read(CHANGES)["screened"]))


def labels(side):
    panels = groups(side)
    rows = {}
    order = {}
    for line in (SRC / f"{side}.tsv").read_text(encoding="utf8").splitlines():
        game, tokens = line.split("\t")
        check(game in panels and game not in order, "Bad title")
        order[game] = line
        panel = panels[game]
        local = {}
        for cell in tokens.split() if tokens != "-" else []:
            match = re.fullmatch(r"([A-Z])([0-9]+)([SR])", cell)
            check(match is not None, "Bad code in game " + game)
            key = panel["left"][match[1]], panel["right"][match[2]]
            check(key not in local, "Repeated cell")
            local[key] = match[3]
        for r in panel["left"].values():
            for u in panel["right"].values():
                check((r, u) not in rows, "Repeated opportunity")
                rows[r, u] = local.get((r, u), "N")
    check(order.keys() == panels.keys(), "Unfinished worksheet")
    return rows


def freeze():
    first = {s: labels(s) for s in FIRST}
    for s, r in first.items():
        print(s, Counter(r.values()))
    return dict(
        lock=file_hash(SRC / "lock.json"), sheets={s: file_hash(SRC / f"{s}.tsv") for s in FIRST}
    )


def present(side):
    if side == "joint":
        check(read(SRC / "two.json") == freeze(), "Changed first pass")
    panels = groups(side)
    pack = read(BASE)
    update = read(CHANGES)["eligible"]
    members = {p["receipt"]: p for p in pack["links"]}
    for name, panel in panels.items():
        print("\n", name)
        used = {}
        for label, key in panel["left"].items():
            if side == "joint":
                link = members[key]
                print(label, link["operation"])
                for k in (link["rule"], link["player"]):
                    print(" ", used.get(k) or pack["cards"][k]["statement"])
                    if k not in used:
                        used[k] = "same as " + label
            else:
                print(label, pack["cards"][key]["statement"])
        for label, key in panel["right"].items():
            print(label, update[key]["statement"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage", choices=["before", *FIRST, "freeze", "joint"])
    stage = cli.parse_args().stage
    if stage == "before":
        before()
    elif stage == "freeze":
        save(SRC / "two.json", freeze())
    else:
        present(stage)
