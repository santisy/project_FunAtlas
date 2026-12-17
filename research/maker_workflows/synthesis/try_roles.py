"""Separate development comparison of a common writer on anchored and set-based retrieval."""

import argparse
import csv

from funatlas.studio.snapshot import load

from .cohort import ROOT, read
from .judging import align, issue, outputs, summarize
from .meter import SCALE
from .practice import tasks
from .routes import run

HERE = ROOT / "pilot/roles"


def pilot(*, live=False, score=False):
    trial = tasks()
    if not score:
        run(HERE, trial, live, ceiling=15 * SCALE // 10, wanted={"A", "E", "L"}, also_legacy=True)
    with (ROOT / "pilot/paired.tsv").open() as f:
        for q, t in zip(trial, csv.DictReader(f, delimiter="\t"), strict=True):
            trial[q]["criterion"] = t["criterion"]
    visible = outputs(load().pack, read(HERE / "answers.json"))
    if score:
        marks = align(HERE / "read", trial, visible)
        print(summarize(marks, trial))
    else:
        issue(HERE / "read", trial, visible)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--score", action="store_true")
    pilot(**vars(ap.parse_args()))
