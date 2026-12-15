"""Replay study routing on one small authored contrast set. This measures retrieval only."""

import argparse
import csv
import json
from collections import Counter
from hashlib import sha256

from funatlas.config import Settings
from funatlas.flash import request_digest
from funatlas.studio.consult import Question, consult
from funatlas.studio.reader import critique, select
from funatlas.studio.retrieval import fuse, rank
from funatlas.studio.service import open_library

from .advisory import QUERIES
from .release import INFERENCE, RESULTS, by_label

SYSTEMS = ("lexical", "vector", "fusion", "hybrid", "flash")
GROUP = {"d": "direct", "h": "paraphrase", "n": "outside"}


def evaluate(lib, rows, receipts):
    if not lib.encoder:
        raise ValueError("Routing comparison requires the pinned encoder")
    seen = set()
    for row in rows:
        key, query = row["id"], row["question"]
        if row["expected"] != "-" and row["expected"] not in lib.pack.studies:
            raise ValueError("Unknown target")

        def replay(kind, body, task=key):
            label = f"advisor-{task}-{kind}"
            if label in seen:
                raise ValueError("Receipt already used")
            if receipts[label].input_sha256 != request_digest(body):
                raise ValueError("Query or routing prompt changed")
            seen.add(label)
            return receipts[label]

        with lib.read() as conn:
            result = rank(conn, lib, query)
        choice = select(lib.pack, query, replay)
        check = None
        if choice and choice.study:
            check = critique(lib.pack.studies[choice.study], query, replay)
        predictions = {
            "lexical": result.lexical[:3],
            "vector": result.vector[:3],
            "fusion": fuse(result.lexical, result.vector)[:3],
            "hybrid": result.study_ids(lib.pack, "hybrid")[:3],
            "flash": [choice.study] if choice and choice.study else [],
        }
        served = consult(lib, Question(query=query))
        yield dict(
            id=key,
            group=GROUP[key[0]],
            gold=None if row["expected"] == "-" else row["expected"],
            ranks=predictions,
            invalid="route" if not choice else "challenge" if choice.study and not check else None,
            reader_view=choice.view if choice else None,
            concern=check.concern if check else None,
            has_cue=result.matches.grounded,
            serving=dict(
                status=served.status,
                study=served.plan.study if served.plan else None,
                alternatives=[o.study for o in served.options],
            ),
        )
    if seen != {label for label in receipts if label.startswith("advisor-")}:
        raise ValueError("Unmatched advisory receipts")


def aggregate(results):
    out = {}
    for group in GROUP.values():
        tasks = [r for r in results if r["group"] == group]
        if not tasks:
            raise ValueError("Missing comparison stratum")
        models = {}
        for name in SYSTEMS:
            ranked = [(r["ranks"][name], r["gold"]) for r in tasks]
            entry = {"answered": sum(bool(p) for p, _ in ranked)}
            if name == "flash":
                entry["invalid_routes"] = sum(r["invalid"] == "route" for r in tasks)
                entry["invalid_challenges"] = sum(r["invalid"] == "challenge" for r in tasks)
            if group == "outside":
                entry["abstentions"] = (
                    len(tasks) - entry["answered"] - entry.get("invalid_routes", 0)
                )
            else:
                entry["top1"] = sum(p[:1] == [g] for p, g in ranked)
                if name != "flash":
                    entry["top3"] = sum(g in p for p, g in ranked)
            models[name] = entry
        decisions = [r["serving"] for r in tasks]
        out[group] = {
            "n": len(tasks),
            "metrics": models,
            "serving_after_development": {
                "status": dict(sorted(Counter(d["status"] for d in decisions).items())),
                "matched_target": sum(r["serving"]["study"] == r["gold"] for r in tasks),
                "wrong_plan": sum(
                    r["serving"]["study"] is not None and r["serving"]["study"] != r["gold"]
                    for r in tasks
                ),
            },
        }
    return out


def benchmark(lib):
    digest = sha256(QUERIES.read_bytes()).hexdigest()
    if digest != QUERIES.with_name("queries.sha256").read_text().split()[0]:
        raise ValueError("Authored query set changed")
    with QUERIES.open() as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    results = list(evaluate(lib, rows, by_label(INFERENCE)))
    return dict(
        edition=lib.edition,
        queries_sha256=digest,
        summary=aggregate(results),
        challenges=dict(sorted(Counter(x["concern"] for x in results if x["concern"]).items())),
        scope="One author assigned one plausible plan per question. All questions were visible during development. No independent benchmark or estimate of game quality.",
        results=results,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true")
    a = p.parse_args()
    path = RESULTS / "routing.json"
    with open_library(Settings()) as lib:
        report = benchmark(lib)
    if a.write:
        path.write_text(json.dumps(report, indent=2) + "\n")
    elif json.loads(path.read_bytes()) != report:
        raise ValueError(
            "Routing regression or different edition. Inspect the comparison before replacing the reference."
        )
    print(json.dumps(report["summary"], indent=2))
