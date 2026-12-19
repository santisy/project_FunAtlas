"""Prepare the independent check without any scores, ranking numbers or method names."""

from __future__ import annotations

import argparse

from ..author import TASKS
from ..common import check, digest, fingerprint, read, save, seal, sort_key
from ..masked import choose
from .applicability import assignments
from .corpus import HERE, LIB, ROOT
from .retrieve import TOP
from .select import PICKS

FIT_LABELS = HERE / "fit-labels.tsv"


def sample():
    tasks = {k: dict(v, group="primary") for k, v in read(TASKS).items()}
    previous = {q for q, _, _ in choose(tasks)}
    keep = []
    for b in sorted({r["batch"] for r in tasks.values()}):
        active = [
            q
            for q, t in tasks.items()
            if t["batch"] == b and t["status"] == "ok" and q not in previous
        ]
        keep += sorted(active, key=lambda q: sort_key("sample-fit", q))[:2]
    return sorted(keep, key=lambda q: sort_key("mix-fit", q))


def panel():
    keys = sample()
    docs = read(LIB)
    statements, rankings, picks = read(TASKS), read(TOP), read(PICKS)
    rows, lookups = [], []
    for q in keys:
        candidates = assignments(rankings[q], picks[q], docs)
        ids = sorted(set(candidates.values()) - {None}, key=lambda k: sort_key("check-fit", [q, k]))
        lookups.append([q, ids, candidates])
        rows.append({"brief": statements[q]["question"], "notes": [docs[k]["text"] for k in ids]})
    save(ROOT / "blind-fit.json", rows)
    seal(
        "t-read-03",
        method=fingerprint(HERE / "fit-audit.md"),
        program=fingerprint(HERE / "fit_audit.py"),
        panel=digest(rows),
    )
    return rows, lookups


def ratings():
    rows, lookup = panel()
    lines = FIT_LABELS.read_text().strip().splitlines()
    check(len(lines) == len(rows), "Missing judgments")
    out = {}
    for i, ((q, ids, candidates), line) in enumerate(zip(lookup, lines, strict=True), 1):
        index, codes, reason = line.split("\t")
        check(int(index) == i and len(reason) > 8, "Invalid reading")
        if not ids:
            check(codes == "-", "No candidates")
            codes = ""
        check(len(codes) == len(ids) and set(codes) <= set("DPW"), f"Ratings mismatch in {i}")
        out[q] = dict(raw=dict(zip(ids, codes, strict=True)), arms=candidates)
    seal("t-read-04", codes=digest(lines))
    return out


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("start", type=int, nargs="?", default=0)
    cli.add_argument("end", type=int, nargs="?", default=0)
    args = cli.parse_args()
    if args.start:
        for i, row in enumerate(panel()[0][args.start - 1 : args.end], args.start):
            print(i, row["brief"], "||", " | ".join(row["notes"]))
    else:
        print(len(ratings()), "audited questions")
