"""Human-readable evidence checks on old minimally changed requests, including honest misses."""

import argparse

from funatlas.studio.snapshot import load

from .cohort import read
from .controls import BASE, cases
from .judging import align, issue, outputs, summarize


def run(score=False):
    docs = {q: t for q, t in cases().items() if t["stratum"] == "edit" or q.startswith("m")}
    data = read(BASE / "answers.json")
    visible = outputs(load().pack, {k: {q: v[q] for q in docs} for k, v in data.items()})
    folder = BASE / "read"
    if not score:
        issue(folder, docs, visible)
    else:
        marks = align(folder, docs, visible)
        for label in ("edit", "target"):
            print(label, summarize(marks, [q for q, t in docs.items() if t["stratum"] == label]))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--score", action="store_true")
    run(**vars(ap.parse_args()))
