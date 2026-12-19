"""Check source support independently of the frozen match scores."""

from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing

from ..common import REVISION, check, digest, fingerprint, read, save, sort_key
from ..lab.library import Inspect, Released
from . import support
from .inventory import PUBLIC, ROOT, SRC

HOLDS = SRC / "holds.tsv"
OPS = SRC / "operations.tsv"


def keyed(path):
    result = {}
    for row in path.read_text(encoding="utf8").splitlines():
        slot, rest = row.split("\t", 1)
        check(int(slot) not in result, "Duplicate row")
        result[int(slot)] = rest
    return result


def first_pass():
    panel = read(support.READ)
    pairs = support.candidates()
    lock = read(ROOT / "before-support.json")
    check(
        lock
        == dict(
            protocol=fingerprint(SRC / "admission.md"),
            reader=fingerprint(SRC / "support.py"),
            data=digest(panel),
        ),
        "Changed source worksheet",
    )
    codes, notes = keyed(support.LABELS), keyed(HOLDS)
    check(list(codes) == list(range(1, 274)), "Complete all sources in order")
    check({i for i, v in codes.items() if v in {"H", "X"}} == notes.keys(), "Missing reason")
    keys = sorted(
        {k for pair in pairs for k in pair}, key=lambda key: sort_key("admit-member", key)
    )
    check(keys == [r["key"] for r in panel], "Unexpected member order")
    entries = {}
    for i, r in enumerate(panel, 1):
        mark = codes[i]
        check(mark in ("S", "H", "X") if r["passage"] else mark == "-", "Check span access")
        entries[r["key"]] = dict(slot=i, grade=mark, witness=r["witness"], reason=notes.get(i))
    allowed = {k for k, v in entries.items() if v["grade"] == "S"}
    slots = {i: pair for i, pair in enumerate(pairs, 1) if set(pair) <= allowed}
    receipt = dict(
        **lock, support=fingerprint(support.LABELS), holds=fingerprint(HOLDS), slots=digest(slots)
    )
    save(ROOT / "before-operations.json", receipt)
    return entries, slots, receipt


def show(start, end):
    entries, slots, _ = first_pass()
    panel = {r["key"]: r["card"] for r in read(support.READ)}
    print(len(slots), Counter(r["grade"] for r in entries.values()))
    prior = None
    for slot, (r, p) in slots.items():
        if start <= slot <= end:
            print(slot, panel[r] if r != prior else "same", "|", panel[p])
            prior = r


def compile_links():
    entries, slots, receipt = first_pass()
    ops = keyed(OPS)
    check(list(ops) == list(slots), "Review all and only qualified pairs")
    cards, links, rows = {}, [], []
    with closing(Released()) as book:
        source = {r["key"]: r["card"] for r in read(support.READ)}
        for i, (r, p) in enumerate(support.candidates(), 1):
            row = dict(slot=i, rule=r, player=p, operation=None, hold=None)
            rows.append(row)
            if i not in slots:
                row["hold"] = "source"
                continue
            op = ops[i]
            if op.startswith("-\t"):
                row["hold"] = op.split("\t", 1)[1]
                continue
            check(op.isprintable() and 8 <= len(op) <= 94, "Describe the operation")
            row["operation"] = op
            for k, role in ((r, "rule"), (p, "player")):
                v = book.open(Inspect(key=k), book.allowed).model_dump()
                check(
                    v["statement"] == source[k]
                    and v["role"] == role
                    and v["original_span"]["sha256"] == entries[k]["witness"],
                    "Card mismatch",
                )
                cards[k] = v
            check(
                cards[r]["app"] == cards[p]["app"] and cards[r]["document"] != cards[p]["document"],
                "Unrelated records",
            )
            stamp = digest(
                ["funatlas-operation-v1", REVISION, op, cards[r]["source"], cards[p]["source"]]
            )
            links.append(
                dict(
                    rule=r,
                    player=p,
                    slot=i,
                    operation=op,
                    receipt=stamp,
                    genre=book.docs[r]["genre"],
                )
            )
    pack = dict(edition=REVISION, cards=cards, links=links)
    report = dict(
        edition=REVISION,
        support=entries,
        cases=rows,
        method=receipt,
        links=digest(pack),
        operations=fingerprint(OPS),
        compiler=fingerprint(SRC / "admit.py"),
    )
    save(PUBLIC / "link-review.json", report)
    save(PUBLIC / "connections.json", pack)
    print("Links", digest(pack), "Review", digest(report))
    print(
        len(links),
        "pairs",
        len({v["app"] for v in cards.values()}),
        "games",
        Counter(r["role"] for r in cards.values()),
    )
    print(Counter(r["genre"] for r in links), Counter(r["channel"] for r in cards.values()))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--show", nargs=2, type=int)
    args = cli.parse_args()
    if args.show:
        show(*args.show)
    else:
        compile_links()
