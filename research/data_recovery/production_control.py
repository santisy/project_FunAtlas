"""Replay the revised full Flash pipeline and both Decision stages on the same 1,080 holdouts."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from pathlib import Path

from research.label_recovery.panel import check, same_or_new
from scripts.studio.field.decision_cloud import Decisions
from scripts.studio.field.decision_ledger import Ledger

from . import audit_table, blind_index, constraints, entailment, precision, reread, routing, work
from .cards import Card
from .claim_audit import sample
from .claim_report import AUDITS
from .decision_pass import PRIVATE, load
from .filter_draw import PUBLIC
from .queue import file_hash
from .reading import Item
from .receipts import canonical, session
from .run import read_lines, save
from .screen_report import read_public

NAME = "production-cost"
TRACE = PRIVATE / (NAME + ".jsonl")
PLAN = Path(__file__).with_name(NAME + "-plan.md")
SEAL = AUDITS / (NAME + "-sources.json")


def cases(ledger):
    ref, items = [], []
    for row, screening, public in zip(
        load("confirm"),
        read_lines(PRIVATE / "decision-confirm.jsonl"),
        read_public("confirm"),
        strict=True,
    ):
        route = routing.verified(ledger, row, screening)
        check(
            all(row[k] == public[k] for k in ("id", "genre", "group", "language"))
            and screening["tokens"] == public["tokens"]
            and route != "hold",
            "Input changed",
        )
        items.append(Item(row["key"], row["passage"]))
        ref.append(
            dict(
                item=row["key"],
                request=screening["request"],
                pool=public["group"],
                genre=public["genre"],
                language=public["language"],
                route=route,
                id=row["id"],
                tokens=public["tokens"],
            )
        )
    check(
        len(items) == len({i.key for i in items}) == 1080
        and sum(r["route"] == "prioritize" for r in ref) == 605,
        "Expected the complete confirmation frame",
    )
    return ref, items


def assess(ledger, client, cache, item):
    record = constraints.verify(cache, item)
    if record["outcome"] != "review":
        return record
    card = Card.model_validate(record["proposal"])
    evidence = blind_index.read(ledger, client, item, card)
    second = reread.read(cache, item, card)
    record.update(
        independent=evidence,
        index_pass=precision.classification(evidence["scores"], card) == "review",
        reread=second,
        outcome="reread-" + second["decision"],
    )
    if second["decision"] == "ok":
        scope = entailment.check(cache, item, card)
        check("hold" not in scope, "Unresolved scope check")
        record.update(scope=scope, outcome="scope-" + scope["verdict"])
        if scope["verdict"] == "ok":
            record.update(checked=record["proposal"], outcome="supported")
    return record


def freeze(refs, items, results):
    check(len(results) == len(refs) == len(items) == 1080, "Partial control")
    save(TRACE, results)
    source = dict(
        method=work.method(),
        workflow=file_hash(Path(__file__)),
        protocol=file_hash(PLAN),
        frame=file_hash(PUBLIC / "confirm-seal.json"),
        evaluation=file_hash(Path(entailment.__file__)),
        trace=file_hash(TRACE),
        rows=len(results),
        outcome=dict(Counter(r["outcome"] for r in results)),
    )
    same_or_new(SEAL, canonical(source) + b"\n")
    groups = {"passed": [], "held": []}
    for ref, item, row in zip(refs, items, results, strict=True):
        check(
            row["key"] == item.key == ref["item"] and row["screen"] == ref["request"],
            "Control mismatch",
        )
        if "proposal" in row:
            groups["passed" if "checked" in row else "held"].append(
                dict(key=item.key, passage=item.passage, card=row["proposal"])
            )
    sample(
        NAME,
        {"passed": (groups["passed"], len(groups["passed"])), "held": (groups["held"], 40)},
        [SEAL],
    )


def run(*, project=None, workers=8, audit=False):
    ledger = Ledger()
    check(not (audit and project), "The masked audit is offline")
    refs, items = cases(ledger)
    with (
        Decisions(project) if project else nullcontext() as client,
        session(bool(project)) as cache,
        ThreadPoolExecutor(max_workers=workers) as pool,
    ):

        def process(pair):
            ref, item = pair
            return dict(screen=ref["request"], **assess(ledger, client, cache, item))

        results = []
        for r in pool.map(process, zip(refs, items, strict=True)):
            results.append(r)
            if len(results) % 120 == 0:
                print(len(results), sum("checked" in row for row in results), flush=True)
    freeze(refs, items, results)
    if audit:
        print(audit_table.export(NAME, refs, results)["groups"]["all"])
    return refs, results


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--project")
    cli.add_argument("--workers", type=int, choices=range(1, 33), default=8)
    cli.add_argument("--audit", action="store_true")
    run(**vars(cli.parse_args()))
