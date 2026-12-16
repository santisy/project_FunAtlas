"""Measure the same field checks after repairing an unsuccessful output schema."""

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from pathlib import Path
from time import monotonic

from research.label_recovery.panel import same_or_new
from scripts.studio.field.decision_cloud import Decisions
from scripts.studio.field.decision_ledger import Ledger

from . import constraints, independent, precision_trial, prospective
from .audit_table import export
from .claim_audit import sample
from .decision_pass import PRIVATE
from .inventory import MANIFEST, inventory, resolve
from .queue import file_hash
from .receipts import canonical, digest, session
from .restore import FOLDER
from .run import read_lines, save
from .verified_account import read_screened

NAME = "constraints"
LIMITS = {"fresh": 40000, "extension": 26000, "recover": 12688}
INPUT = PRIVATE / (NAME + "-input.jsonl")
OUTPUT = PRIVATE / (NAME + "-output.jsonl")
SEAL = FOLDER / ("audits/" + NAME + "-input.json")
PREVIOUS = (prospective, independent, precision_trial)


def policy():
    return {**precision_trial.policy(), "constraints.py": file_hash(Path(constraints.__file__))}


def draw():
    used = precision_trial.previous(PREVIOUS)
    cells = defaultdict(list)
    with inventory() as db:
        for pool, limit in LIMITS.items():
            count = 0
            for row in db.execute(
                "SELECT * FROM inputs WHERE pool=? AND ordinal<=?", (pool, limit)
            ):
                count += 1
                if row["route"] is None:
                    raise ValueError("Missing passage decision")
                if (
                    row["document"] not in used
                    and row["cohort"] == "candidate"
                    and row["route"] == "prioritize"
                ):
                    cells[pool, row["genre"]].append(row)
            if count != limit:
                raise ValueError("Incomplete source pool")
    rows = []
    for cell in cells.values():
        rows.extend(
            sorted(cell, key=lambda r: digest(("scope-v7/" + r["document"]).encode()))[:120]
        )
    if len(cells) != 18 or len({r["document"] for r in rows}) != 2160:
        raise ValueError("Insufficient unused documents")
    return sorted(rows, key=lambda r: digest(("reader-v7/" + r["document"]).encode()))


def prepare():
    rows = draw()
    save(INPUT, [dict(item=r["item"], source=r["document"], receipt=r["response"]) for r in rows])
    header = dict(
        input=file_hash(INPUT),
        sampling_frame=file_hash(MANIFEST),
        method=policy(),
        prior=[file_hash(t.SEAL) for t in PREVIOUS],
        first_window=LIMITS,
        selection=file_hash(Path(__file__)),
        protocol=file_hash(FOLDER / (NAME + "-plan.md")),
        rows=len(rows),
        games=len({r["app"] for r in rows}),
        languages=dict(Counter(r["language"] for r in rows)),
    )
    same_or_new(SEAL, canonical(header) + b"\n")
    print(NAME, header["games"], header["languages"], header["input"], flush=True)
    return rows


def run(rows, project, workers):
    ledger = Ledger()
    started = monotonic()
    results = []
    totals = Counter()
    with (
        Decisions(project) if project else nullcontext() as client,
        session(bool(project)) as cache,
        ThreadPoolExecutor(max_workers=workers) as pool,
    ):

        def one(r):
            item = read_screened(ledger, r)
            return dict(screen=r["request"], **constraints.inspect(ledger, client, cache, item))

        for row in pool.map(one, rows):
            results.append(row)
            totals[row["outcome"]] += 1
            if len(results) % 180 == 0:
                print(
                    len(results),
                    totals["supported"],
                    round(monotonic() - started, 1),
                    dict(totals),
                    cache.summary(),
                    flush=True,
                )
    save(OUTPUT, results)
    print(file_hash(OUTPUT), ledger.summary())


def packet(rows):
    groups = defaultdict(list)
    for ref, result in zip(rows, read_lines(OUTPUT), strict=True):
        if (ref["item"], ref["request"]) != (result["key"], result["screen"]):
            raise ValueError("Incorrect proposal identity")
        if "proposal" in result:
            label = "passed" if "checked" in result else "held"
            groups[label].append(
                dict(key=result["key"], card=result["proposal"], passage=resolve(ref)["passage"])
            )
    sample(
        NAME,
        {k: (groups[k], min(n, len(groups[k]))) for k, n in (("passed", 160), ("held", 40))},
        [SEAL, INPUT, OUTPUT],
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("prepare", "run", "packet", "audit"))
    cli.add_argument("--live-project")
    cli.add_argument("--workers", type=int, choices=range(1, 49), default=12)
    args = cli.parse_args()
    rows = prepare()
    if args.action == "run":
        run(rows, args.live_project, args.workers)
    if args.action in ("packet", "audit"):
        run(rows, None, 4)
        packet(rows)
    if args.action == "audit":
        report = export(NAME, rows, read_lines(OUTPUT))
        print(report["qualified"], report["agreement"]["passed"])
