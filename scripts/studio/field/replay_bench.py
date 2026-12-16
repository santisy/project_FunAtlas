"""Check order, identity and wall time on the same raw game records with 1 or 2 workers."""

import argparse
import json
import os
import statistics
import time
from collections import Counter
from hashlib import sha256
from pathlib import Path

from funatlas.studio.genres import LABELS

from .annotation import compact
from .audit import require
from .capture import digest
from .loop_sources import inventory
from .release import HOLDS, Registry, ReplayInputs, holds, ordered_checks
from .selection import forum_posts

RUNS = (1, 2, 2, 1)


def ranked(items, limit):
    return sorted(items, key=lambda i: (digest(f"funatlas-replay-bench-1/{i}"), i))[:limit]


def workload(inputs: ReplayInputs):
    pack = inputs.pack
    original = [i for i, g in pack.genres.items() if g == "deckbuilder"]
    selected = ranked(original, 56)
    jobs = [(stage, i) for stage in ("steam", "supplement") for i in sorted(selected)]
    jobs.extend(("forum", i) for i in sorted(ranked(inputs.posts, 16)))
    casual = []
    for g in LABELS.keys() - {"deckbuilder"}:
        casual.extend(ranked((i for i in pack.sampled if pack.genres[i] == g), 20))
    jobs.extend(("casual", i) for i in sorted(casual))
    return jobs


def measure(inputs: ReplayInputs, jobs, workers):
    registry = Registry(inputs.pack, holds(HOLDS))
    started = time.perf_counter()
    checksum = sha256()
    totals = Counter()
    with ordered_checks(inputs, workers) as check:
        for (stage, app), result in zip(jobs, check(jobs), strict=True):
            run, alignment, final, refinement = result
            require(run.plan["app"] == app, "Job order differed")
            rows = list(registry.reconcile(stage, *result))
            totals.update(r[6] for r in rows)
            values = (run.plan, run.results, run.channels, alignment, final, refinement, rows)
            checksum.update((compact(values) + "\n").encode())
    for item in registry.accepted:
        checksum.update((item.model_dump_json(exclude_none=True) + "\n").encode())
    elapsed = time.perf_counter() - started
    return {
        "workers": workers,
        "seconds": round(elapsed, 4),
        "sha256": checksum.hexdigest(),
        "counts": dict(totals),
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--private", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    root = args.private
    inputs = ReplayInputs(
        inventory(),
        root / "production",
        root / "steam",
        root / "casual-steam",
        forum_posts(root / "community/inputs.jsonl"),
    )
    jobs = workload(inputs)
    results = []
    for workers in RUNS:
        row = measure(inputs, jobs, workers)
        print(workers, row["seconds"], row["sha256"], flush=True)
        results.append(row)
    require(len({r["sha256"] for r in results}) == 1, "Changed decisions under parallel replay")
    times = {
        w: statistics.mean(r["seconds"] for r in results if r["workers"] == w)
        for w in sorted(set(RUNS))
    }
    report = {
        "cpu_count": os.process_cpu_count(),
        "jobs": jobs,
        "observations": results,
        "mean_seconds": times,
        "speedup": round(times[1] / times[2], 3),
    }
    with args.out.open("x") as stream:
        stream.write(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
