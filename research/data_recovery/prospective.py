"""Freeze a source-disjoint probe of the two-provider workflow, then replay from receipts."""

import argparse
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from pathlib import Path

from research.label_recovery.panel import same_or_new
from scripts.studio.field.decision_cloud import Decisions
from scripts.studio.field.decision_ledger import Ledger

from .claim_audit import sample
from .decision_pass import PRIVATE
from .inventory import MANIFEST, inventory, resolve
from .queue import file_hash
from .receipts import canonical, digest, session
from .restore import FOLDER
from .run import read_lines, save
from .verified_account import assess, method, read_screened

LIMITS = {"fresh": 20_000, "extension": 14_000, "recover": 12_688}
SIZES = {"english": 70, "schinese": 30}
INPUT = PRIVATE / "prospective-input.jsonl"
OUTPUT = PRIVATE / "prospective-output.jsonl"
SEAL = FOLDER / "audits/prospective-input.json"


def draw():
    groups = defaultdict(list)
    with inventory() as db:
        for pool, n in LIMITS.items():
            count = 0
            for row in db.execute("SELECT * FROM inputs WHERE pool=? AND ordinal<=?", (pool, n)):
                if not row["route"]:
                    raise ValueError("Incomplete sampling frame")
                count += 1
                if row["cohort"] == "candidate" and row["route"] == "prioritize":
                    groups[pool, row["genre"], row["language"]].append(row)
            if count != n:
                raise ValueError("Missing queue positions")
    if len(groups) != 36:
        raise ValueError("Incomplete strata")
    take = []
    for (_, _, lang), members in sorted(groups.items()):
        ranked = sorted(members, key=lambda r: digest(("trial-v4/" + r["document"]).encode()))
        if len(ranked) < SIZES[lang]:
            raise ValueError("Too few priority documents")
        take.extend(ranked[: SIZES[lang]])
    return sorted(take, key=lambda r: digest(("read-v4/" + r["document"]).encode()))


def prepare():
    selected = draw()
    save(
        INPUT,
        [{"item": r["item"], "source": r["document"], "receipt": r["response"]} for r in selected],
    )
    stats = {
        "selection": file_hash(Path(__file__)),
        "sampling_frame": file_hash(MANIFEST),
        "protocol": file_hash(FOLDER / "prospective-plan.md"),
        "method": method(),
        "input": file_hash(INPUT),
        "rows": len(selected),
        "games": len({r["app"] for r in selected}),
        "first_window": LIMITS,
        "size_per_pool_genre": SIZES,
        "high_score": sum(r["useful"] >= 0.7 for r in selected),
    }
    same_or_new(SEAL, canonical(stats) + b"\n")
    print(stats, flush=True)
    return selected


def run(rows, project, workers):
    ledger = Ledger()
    started = time.monotonic()
    results = []
    hist = Counter()
    with (
        Decisions(project) if project else nullcontext() as client,
        session(bool(project)) as cache,
        ThreadPoolExecutor(max_workers=workers) as pool,
    ):

        def process(row):
            item = read_screened(ledger, row)
            return {"screen": row["request"], **assess(ledger, client, cache, item)}

        for result in pool.map(process, rows):
            results.append(result)
            hist[result["outcome"]] += 1
            if len(results) % 150 == 0:
                print(
                    len(results),
                    dict(hist),
                    round(time.monotonic() - started, 1),
                    cache.summary(),
                    flush=True,
                )
    save(OUTPUT, results)
    print(file_hash(OUTPUT), ledger.summary())


def packet(rows):
    groups = {"passed": [], "held": []}
    for ref, result in zip(rows, read_lines(OUTPUT), strict=True):
        if (ref["item"], ref["request"]) != (result["key"], result["screen"]):
            raise ValueError("Unexpected proposal")
        if "proposal" in result:
            label = "passed" if "checked" in result else "held"
            groups[label].append(
                {
                    "key": result["key"],
                    "card": result.get("checked", result["proposal"]),
                    "passage": resolve(ref)["passage"],
                }
            )
    print({k: len(v) for k, v in groups.items()})
    sample(
        "prospective",
        {k: (v, min(len(v), 160 if k == "passed" else 40)) for k, v in groups.items()},
        [SEAL, INPUT, OUTPUT],
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("prepare", "run", "packet"))
    cli.add_argument("--live-project")
    cli.add_argument("--workers", type=int, choices=range(1, 61), default=8)
    args = cli.parse_args()
    rows = prepare()
    if args.action == "run":
        run(rows, args.live_project, args.workers)
    if args.action == "packet":
        packet(rows)
