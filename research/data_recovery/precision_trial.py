"""Replay a fresh, masked test of evidence selection before publishing larger batches."""

import argparse
import json
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from pathlib import Path

from research.label_recovery.panel import same_or_new
from scripts.studio.field.decision_cloud import Decisions
from scripts.studio.field.decision_ledger import Ledger

from . import independent, precision, prospective, reread
from .audit_table import export
from .claim_audit import sample
from .decision_pass import PRIVATE
from .inventory import MANIFEST, inventory, resolve
from .queue import file_hash
from .receipts import canonical, digest, session
from .restore import FOLDER
from .run import read_lines, save
from .verified_account import read_screened

NAME = "precision"
LIMITS = {"fresh": 35000, "extension": 22000, "recover": 12688}
SIZES = {"english": 100, "schinese": 40}
INPUT = PRIVATE / (NAME + "-input.jsonl")
OUTPUT = PRIVATE / (NAME + "-output.jsonl")
SEAL = FOLDER / ("audits/" + NAME + "-input.json")


def previous(trials):
    used = set()
    for trial in trials:
        summary = json.loads(trial.SEAL.read_bytes())
        if summary["sampling_frame"] != file_hash(MANIFEST) or summary["input"] != file_hash(
            trial.INPUT
        ):
            raise ValueError("Different audit or inventory")
        rows = list(read_lines(trial.INPUT))
        docs = {r["source"] for r in rows}
        if len(docs) != len(rows) or len(rows) != summary["rows"] or used & docs:
            raise ValueError("Overlapping audit sources")
        used.update(docs)
    return used


def policy():
    return {
        **independent.policy(),
        **{p.name: file_hash(p) for p in (Path(precision.__file__), Path(reread.__file__))},
    }


def selection():
    used = previous((prospective, independent))
    groups = defaultdict(list)
    with inventory() as db:
        for pool, limit in LIMITS.items():
            count = 0
            for row in db.execute(
                "SELECT * FROM inputs WHERE pool=? AND ordinal<=?", (pool, limit)
            ):
                count += 1
                if not row["route"]:
                    raise ValueError("Unscored passage")
                if (
                    row["cohort"] == "candidate"
                    and row["route"] == "prioritize"
                    and row["document"] not in used
                ):
                    groups[pool, row["genre"], row["language"]].append(row)
            if count != limit:
                raise ValueError("Incomplete frame")
    selected = []
    for (_, _, lang), rows in sorted(groups.items()):
        selected.extend(
            sorted(rows, key=lambda r: digest(("narrow/6/" + r["document"]).encode()))[
                : SIZES[lang]
            ]
        )
    if len(groups) != 36 or len({r["document"] for r in selected}) != 2520:
        raise ValueError("Insufficient eligible passages")
    return sorted(selected, key=lambda r: digest(("order/6/" + r["document"]).encode()))


def prepare():
    rows = selection()
    save(INPUT, [dict(item=r["item"], source=r["document"], receipt=r["response"]) for r in rows])
    header = dict(
        sampling_frame=file_hash(MANIFEST),
        input=file_hash(INPUT),
        method=policy(),
        prior=[file_hash(t.SEAL) for t in (prospective, independent)],
        selection=file_hash(Path(__file__)),
        protocol=file_hash(FOLDER / (NAME + "-plan.md")),
        first_window=LIMITS,
        size_per_pool_genre=SIZES,
        rows=len(rows),
        games=len({r["app"] for r in rows}),
    )
    same_or_new(SEAL, canonical(header) + b"\n")
    print(NAME, header["rows"], header["games"], header["input"], flush=True)
    return rows


def run(rows, project, workers):
    begin = time.monotonic()
    ledger = Ledger()
    totals = Counter()
    results = []
    with (
        Decisions(project) if project else nullcontext() as client,
        session(bool(project)) as cache,
        ThreadPoolExecutor(max_workers=workers) as pool,
    ):

        def check(r):
            item = read_screened(ledger, r)
            return dict(screen=r["request"], **precision.inspect(ledger, client, cache, item))

        for result in pool.map(check, rows):
            results.append(result)
            totals[result["outcome"]] += 1
            if len(results) % 180 == 0:
                print(
                    len(results),
                    round(time.monotonic() - begin, 1),
                    dict(totals),
                    cache.summary(),
                    flush=True,
                )
    save(OUTPUT, results)
    print(file_hash(OUTPUT), ledger.summary())


def packet(rows):
    groups = defaultdict(list)
    for ref, record in zip(rows, read_lines(OUTPUT), strict=True):
        if (ref["item"], ref["request"]) != (record["key"], record["screen"]):
            raise ValueError("Incorrect candidate identity")
        if "proposal" in record:
            name = "passed" if "checked" in record else "held"
            groups[name].append(
                dict(key=record["key"], card=record["proposal"], passage=resolve(ref)["passage"])
            )
    sample(
        NAME,
        {k: (groups[k], min(len(groups[k]), n)) for k, n in (("passed", 160), ("held", 40))},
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
    if args.action in ("audit", "packet"):
        run(rows, None, 4)
        packet(rows)
    if args.action == "audit":
        report = export(NAME, rows, read_lines(OUTPUT))
        print(report["qualified"], report["agreement"]["passed"])
