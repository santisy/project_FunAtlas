"""Use old open questions and the dedicated two-source pilot. Leave all new inputs sealed."""

import argparse
import csv

from funatlas.studio.snapshot import load
from research.maker_workflows.engine.agent_cases import cases

from .cohort import ROOT, development, read
from .judging import align, issue, outputs, summarize
from .meter import SCALE
from .practice import tasks
from .routes import run

DIR = ROOT / "pilot/challenge"


def questions(*, review=False):
    raw = {**development(), **tasks()}
    if review:
        old = cases()
        for q in development():
            raw[q]["criterion"] = (
                old[q].get("criterion")
                or "One personal report answering all material parts of this question."
            )
        with (ROOT / "pilot/paired.tsv").open() as f:
            for q, t in zip(tasks(), csv.DictReader(f, delimiter="\t"), strict=True):
                raw[q]["criterion"] = t["criterion"]
    return raw


def evaluate(score=False):
    arm = outputs(load().pack, read(DIR / "answers.json"))
    trial = questions(review=True)
    folder = DIR / "read"
    if not score:
        issue(folder, trial, arm)
    else:
        metrics = align(folder, trial, arm)
        print("single", summarize(metrics, development()))
        print("pairs", summarize(metrics, tasks()))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--score", action="store_true")
    args = ap.parse_args()
    if not args.score:
        run(
            DIR,
            questions(),
            args.live,
            ceiling=19 * SCALE // 10,
            wanted={"A", "S", "L", "E"},
            also_legacy=True,
            challenge=True,
        )
    evaluate(score=args.score)
