"""Render local, unordered passages. Never display memberships or model scores."""

from __future__ import annotations

import argparse
from collections import Counter

from ..common import check, digest, fingerprint, read, save
from ..secondary import table
from .rank import PUBLIC, inventory
from .schedule import isolation, labels, panel, sheet
from .source import DATA, FRAME, SOURCE, visible


def inputs():
    ranks = read(PUBLIC)
    check(
        ranks["inputs"] == read(SOURCE / "before.json") == inventory(), "Recheck source commitments"
    )
    all_rows = panel(read(DATA / "link-grades.json"), ranks)
    review = sheet(all_rows)
    frame = read(FRAME)
    spans = [v["text"] for _, v in sorted(frame["items"].items())]
    bound = dict(
        before=fingerprint(SOURCE / "before.json"),
        population=fingerprint(PUBLIC),
        script=fingerprint(SOURCE / "schedule.py"),
        view=fingerprint(SOURCE / "read.py"),
        order=digest(review),
        plan=digest(all_rows),
        method=fingerprint(SOURCE / "tally.py"),
    )
    save(SOURCE / "order.json", bound)
    return frame["queries"], spans, all_rows, review


def run(step, start, stop):
    questions, spans, panels, groups = inputs()
    if step == "size":
        print("Title rows", len(groups), "cells", sum(len(s) for _, s in groups))
        print("Read sizes", Counter(len(s) for _, s in groups))
        print("Characters", sum(len(spans[i]) for _, s in groups for i in s))
        return
    if step == "second":
        first = labels(panels, table(SOURCE / "first.tsv"))
        isolated = isolation(first)
        save(
            SOURCE / "recheck.json",
            dict(
                previous=fingerprint(SOURCE / "order.json"),
                first=fingerprint(SOURCE / "first.tsv"),
                order=digest(isolated),
            ),
        )
        groups = [(k, [i]) for k, i in isolated]
        print("Isolated", len(groups))
    for n, (key, indices) in enumerate(groups, 1):
        if start <= n <= stop:
            print(n, questions[key])
            for j, i in enumerate(indices):
                text = spans[i]
                check(visible(text), "Unsafe input")
                print(str(j + 1) + " |", text)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=("size", "first", "second"))
    parser.add_argument("start", type=int, nargs="?", default=0)
    parser.add_argument("stop", type=int, nargs="?", default=0)
    args = parser.parse_args()
    run(args.step, args.start, args.stop)
