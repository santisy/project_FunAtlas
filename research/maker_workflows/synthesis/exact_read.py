"""Matched masked re-reading of hosted responses and hosted-selected records without commentary."""

import argparse

from funatlas.studio.snapshot import load

from . import judging
from .cohort import ROOT, immutable, read, require
from .confirmation_run import PUBLIC, questions
from .targets import BASE, trial

OUT = ROOT / "exact"


def emit(pack):
    rows = read(BASE / "answers.json")
    direct = judging.outputs(pack, {m: rows[m] for m in ("A", "L")})
    seen = read(ROOT / "quick/replication/mcp.json")
    first = judging.outputs(
        pack,
        {
            "K": {
                q: dict(
                    keys=v["selected"][:1], draft=dict(missing=None, hypothesis=None, test=None)
                )
                for q, v in seen.items()
            }
        },
    )
    data = {k: {"t" + q: v for q, v in row.items()} for k, row in {**direct, **first}.items()}
    fixed = {"t" + q: r for q, r in trial(True).items()}
    original = questions(review=True)
    free = {"f" + q: r for q, r in original.items() if r["kind"] in ("action", "reaction")}
    records = read(PUBLIC / "answers.json")
    other = judging.outputs(
        pack, {k: {q: v for q, v in records[k].items() if "f" + q in free} for k in ("A", "L")}
    )
    for k in other:
        data[k].update({"f" + q: v for q, v in other[k].items()})
    data["N"] = {
        q: (
            dict(observations=v["observations"], missing=None, hypothesis=None, test=None)
            if v
            else None
        )
        for q, v in data["L"].items()
    }
    # Structural blanks for the unmeasured arm are excluded from the open subset report.
    data["K"].update({q: None for q in free})
    require(
        [q for q, v in data["N"].items() if v and len(v["observations"]) > 1] == ["fe18"],
        "Changed multi-citation exception",
    )
    require(len(fixed) == 96 and len(free) == 36, "Changed split")
    return fixed, free, data


def evaluate(score=False):
    fixed, free, data = emit(load().pack)
    all_tasks = {**fixed, **free}
    if not score:
        judging.issue(OUT, all_tasks, data, 3)
        return
    metrics = judging.align(OUT, all_tasks, data, 3)
    summary = {}
    for name, subset in (("controls", fixed), ("open", free)):
        active = {k: v for k, v in metrics.items() if k != "K" or name == "controls"}
        counts = judging.summarize(active, subset)
        compared = {
            a + b: {
                m: judging.pairs(active[a], active[b], subset, m)
                for m in ("complete", "useful", "flag")
            }
            for a, b in ("LN", "AK", "LK")
            if b in active
        }
        summary[name] = dict(counts=counts, paired=compared)
        print(name, counts, flush=True)
    immutable(OUT / "summary.json", summary)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--score", action="store_true")
    evaluate(ap.parse_args().score)
