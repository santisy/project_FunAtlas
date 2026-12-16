"""Sealed follow-up with a new set of reviews and unprompted topic and type selection."""

import argparse
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from pathlib import Path

from research.label_recovery.panel import same_or_new
from scripts.studio.field.decision_cloud import Decisions
from scripts.studio.field.decision_ledger import Ledger

from . import blind_index, clauses, clauses_trial, prospective
from .audit_table import export
from .claim_audit import sample
from .decision_pass import PRIVATE
from .inventory import MANIFEST, inventory, resolve
from .queue import file_hash
from .receipts import canonical, digest, session
from .restore import FOLDER
from .run import read_lines, save
from .verified_account import method, read_screened

LIMITS = {"fresh": 30_000, "extension": 20_000, "recover": 12_688}
NAME = "independent"
INPUT = PRIVATE / (NAME + "-input.jsonl")
OUTPUT = PRIVATE / (NAME + "-output.jsonl")
SEAL = FOLDER / ("audits/" + NAME + "-input.json")


def selection():
    old = {r["document"] for r in prospective.prepare()}
    groups = defaultdict(list)
    with inventory() as db:
        for pool, limit in LIMITS.items():
            seen = 0
            for row in db.execute(
                "SELECT * FROM inputs WHERE pool=? AND ordinal<=?", (pool, limit)
            ):
                seen += 1
                if row["route"] is None:
                    raise ValueError("Missing decision")
                if (
                    row["cohort"] != "candidate"
                    or row["route"] != "prioritize"
                    or row["document"] in old
                ):
                    continue
                groups[(pool, row["genre"], row["language"])].append(row)
            if seen != limit:
                raise ValueError("Incomplete frame")
    take = []
    for (_, _, lang), rows in sorted(groups.items()):
        n = prospective.SIZES[lang]
        if len(rows) < n:
            raise ValueError("Stratum too small")
        take.extend(
            sorted(rows, key=lambda r: digest(("unprompted/5/" + r["document"]).encode()))[:n]
        )
    if len(groups) != 36 or len({r["document"] for r in take}) != 1800:
        raise ValueError("Incorrect draw")
    return sorted(take, key=lambda r: digest(("shuffle/5/" + r["document"]).encode()))


def policy():
    return {
        **method(),
        **{
            p.name: file_hash(p)
            for p in (
                Path(blind_index.__file__),
                Path(clauses.__file__),
                Path(clauses_trial.__file__),
            )
        },
    }


def prepare():
    rows = selection()
    save(INPUT, [dict(item=r["item"], source=r["document"], receipt=r["response"]) for r in rows])
    stats = dict(
        input=file_hash(INPUT),
        previous=file_hash(prospective.SEAL),
        sampling_frame=file_hash(MANIFEST),
        protocol=file_hash(FOLDER / (NAME + "-plan.md")),
        method=policy(),
        selection=file_hash(Path(__file__)),
        rows=len(rows),
        games=len({r["app"] for r in rows}),
        first_window=LIMITS,
        size_per_pool_genre=prospective.SIZES,
        high_score=sum(r["useful"] >= 0.7 for r in rows),
    )
    same_or_new(SEAL, canonical(stats) + b"\n")
    print(NAME, stats["input"], stats["games"], stats["high_score"], flush=True)
    return rows


def run(rows, project, workers):
    ledger = Ledger()
    count = Counter()
    results = []
    start = time.monotonic()
    with (
        Decisions(project) if project else nullcontext() as client,
        session(bool(project)) as cache,
        ThreadPoolExecutor(max_workers=workers) as pool,
    ):

        def inspect(r):
            item = read_screened(ledger, r)
            return {"screen": r["request"], **clauses_trial.inspect(ledger, client, cache, item)}

        for row in pool.map(inspect, rows):
            results.append(row)
            count[row["outcome"]] += 1
            if len(results) % 150 == 0:
                print(
                    len(results),
                    dict(count),
                    round(time.monotonic() - start, 1),
                    cache.summary(),
                    flush=True,
                )
    save(OUTPUT, results)
    print(file_hash(OUTPUT), ledger.summary())


def packet(rows):
    groups = {"held": [], "passed": []}
    for ref, result in zip(rows, read_lines(OUTPUT), strict=True):
        if (ref["item"], ref["request"]) != (result["key"], result["screen"]):
            raise ValueError("Mismatched result")
        if "proposal" in result:
            label = "passed" if "checked" in result else "held"
            groups[label].append(
                {
                    "key": ref["item"],
                    "passage": resolve(ref)["passage"],
                    "card": result.get("checked", result["proposal"]),
                }
            )
    sample(
        NAME,
        {k: (v, min(len(v), 160 if k == "passed" else 40)) for k, v in groups.items()},
        [SEAL, INPUT, OUTPUT],
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("prepare", "run", "packet", "audit"))
    cli.add_argument("--live-project")
    cli.add_argument("--workers", type=int, choices=range(1, 45), default=8)
    args = cli.parse_args()
    rows = prepare()
    if args.action == "run":
        run(rows, args.live_project, args.workers)
    if args.action in ("packet", "audit"):
        run(rows, None, 4)
        packet(rows)
    if args.action == "audit":
        print(export(NAME, rows, read_lines(OUTPUT)))
