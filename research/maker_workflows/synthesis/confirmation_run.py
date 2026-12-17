"""Blinded prospective study on a sealed question set. Each stage is explicit, offline by default."""

import argparse
import asyncio
from collections import Counter
from time import perf_counter

from funatlas.studio import snapshot
from funatlas.studio.research_plan import Plan
from scripts.studio.field.release import SENSITIVE

from . import judging, maker, recorded, routes
from .archive import PRIVATE, home, retrieve
from .archive_search import collect, load
from .cohort import ROOT, fingerprint, fresh, immutable, read, require
from .meter import SCALE
from .seal import verify

PUBLIC = ROOT / "fresh"
LOCAL = PRIVATE / "prospective"
CLIENTS = LOCAL / "client"
DESK = PUBLIC / "review"


def questions(review=False):
    lock = verify()
    data = fresh(review=review)
    require(
        fingerprint(data) == lock["criteria" if review else "questions"],
        "Changed confirmation questions",
    )
    return data


def evaluate_public(*, score=False):
    trial = questions(review=True)
    answers = read(PUBLIC / "answers.json")
    visible = judging.outputs(snapshot.load().pack, answers)
    if not score:
        judging.issue(DESK, trial, visible, 3)
    else:
        scores = judging.align(DESK, trial, visible, 3)
        summary(scores, trial, DESK)


def archive_trial():
    home()
    tasks = questions()
    queries = {
        q: Plan.model_validate(r) if r else None for q, r in read(PUBLIC / "plans.json").items()
    }
    collect(tasks, queries, "prospective", budget=48)
    print("Ready for archive validation", len(tasks), flush=True)


def issue_clients():
    tasks = questions()
    source = load("prospective", tasks)
    picks = {}
    times = {}
    for q, t in tasks.items():
        start = perf_counter()
        hits = retrieve(t["genre"], t["question"], limit=80)
        seen = set()
        picks[q] = []
        for h in hits:
            if not SENSITIVE.search(h.text) and h.sha256 not in seen:
                picks[q].append(h)
                seen.add(h.sha256)
            if len(picks[q]) == 8:
                break
        times[q] = round((perf_counter() - start) * 1000, 3)
    if not (LOCAL / "baseline-ms.json").exists():
        immutable(LOCAL / "baseline-ms.json", times)
    raw = {"R": picks, "V": {q: row["varied"][:8] for q, row in source.items()}}
    pack = snapshot.load().pack
    private = maker.private(pack, tasks, raw)
    immutable(
        LOCAL / "references.json",
        {m: {q: [h.key for h in rows] for q, rows in byq.items()} for m, byq in raw.items()},
    )
    require(set(read(PUBLIC / "mcp.json")) == set(tasks), "Run the MCP validation first")
    windows = read(PUBLIC / "windows.json")
    public = maker.public(pack, {m: windows[m] for m in ("A", "E")})
    print(
        "Verified matching packets",
        Counter(len(v) for x in [*private.values(), *public.values()] for v in x.values()),
        flush=True,
    )
    maker.send(CLIENTS, tasks, {**public, **private}, size=24)


def summary(metrics, trial, folder):
    result = {}
    for label, types in (
        ("personal", {"action", "reaction"}),
        ("combined", {"synthesis", "contrast"}),
    ):
        subset = [q for q, r in trial.items() if r["kind"] in types]
        require(len(subset) == 36, "Wrong cohort")
        scores = judging.summarize(metrics, subset)
        comparisons = {}
        for a, b in (("A", "E"), ("S", "E"), ("R", "V")):
            if a in metrics and b in metrics:
                comparisons[a + b] = {
                    measure: judging.pairs(metrics[a], metrics[b], subset, measure)
                    for measure in ("complete", "useful", "flag")
                }
        result[label] = dict(
            counts=scores,
            comparisons=comparisons,
            authors={
                author: judging.summarize(metrics, [q for q in subset if q.startswith(author[0])])
                for author in ("ash", "elm", "oak")
            },
        )
        print(label, scores, flush=True)
    immutable(folder / "summary.json", result)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "stage",
        choices=(
            "public",
            "mcp",
            "archive",
            "packet",
            "public-read",
            "public-score",
            "maker-read",
            "maker-score",
        ),
    )
    ap.add_argument("--live", action="store_true")
    args = ap.parse_args()
    if args.live and args.stage != "public":
        ap.error("Only the public arm has provider access")
    if args.stage == "public":
        routes.run(
            PUBLIC,
            questions(),
            args.live,
            ceiling=407 * SCALE // 100,
            also_legacy=True,
            challenge=True,
            bound=True,
        )
    if args.stage == "mcp":
        asyncio.run(recorded.run(PUBLIC, questions()))
    if args.stage == "archive":
        archive_trial()
    if args.stage == "packet":
        issue_clients()
    if args.stage.startswith("public-"):
        evaluate_public(score=args.stage.endswith("-score"))
    if args.stage.startswith("maker-"):
        trial = questions(review=True)
        grading = args.stage.endswith("-score")
        maker.evaluate(CLIENTS, trial, score=grading, splits=3)
        if grading:
            summary(read(CLIENTS / "review/metrics.json"), trial, CLIENTS / "review")


if __name__ == "__main__":
    main()
