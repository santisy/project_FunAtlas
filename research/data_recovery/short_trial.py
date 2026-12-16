"""Test shorter statements on priority passages while keeping application identity private."""

import argparse
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext

from scripts.studio.field.decision_cloud import CloudError, Decisions
from scripts.studio.field.decision_ledger import Ledger

from . import atomic, detail_check
from .cards import Card
from .decision_pass import PRIVATE, load
from .queue import file_hash
from .reading import Item
from .receipts import session
from .routing import register, verified
from .run import read_lines, save
from .specific import trim

MINIMUM = {
    "actor": 0.7,
    "strength": 0.7,
    "details": 0.7,
    "logic": 0.7,
    "interaction": 0.68,
    "mode": 0.5,
    "topic": 0.5,
    "mechanic": 0.6,
}


def screen_card(ledger, client, item, card):
    for attempt in range(5):
        try:
            return detail_check.assess(ledger, client, item, card)
        except CloudError as e:
            if e.code not in (401, 429, 500, 502, 503, 504) or attempt == 4:
                raise
            time.sleep(2**attempt)


def quality_gate(scores):
    if not scores:
        return "no-scores"
    for field, minimum in MINIMUM.items():
        if scores[field] < minimum:
            return "low-" + field
    return "review"


def atomic_pass(ledger, client, cache, item, *, both=False):
    result = atomic.draft(cache, item)
    result["outcome"] = result["draft"]
    if "proposal" not in result:
        return result
    card = Card.model_validate(result["proposal"])
    result["independent"] = screen_card(ledger, client, item, card)
    scores = result["independent"]["scores"]
    outcome = quality_gate(scores)
    if outcome != "review":
        return {**result, "outcome": outcome}
    if both:
        result["quick"] = atomic.critique(cache, item, card, "quick")
    final = atomic.critique(cache, item, card)
    result.update(final_request=final["request"], outcome=final["verdict"])
    if final["verdict"] == "ok":
        flags = {k: scores.get(k, 0) >= 0.85 for k in ("condition", "response")}
        if not all(flags.values()):
            flags = {"condition": False, "response": False}
        result["checked"] = trim(card, scores, flags).model_dump()
        result["outcome"] = "supported"
    return result


def run(project, workers):
    register()
    ledger = Ledger()
    records = list(load("confirm"))
    decisions = read_lines(PRIVATE / "decision-confirm.jsonl")
    earlier = read_lines(PRIVATE / "specific-confirm.jsonl")
    inputs = list(zip(records, decisions, earlier, strict=True))
    if any(r["key"] != d["key"] or r["key"] != e["key"] for r, d, e in inputs):
        raise ValueError("Pair mismatch")
    started = time.monotonic()
    results = []
    histogram = Counter()
    with (
        Decisions(project) if project else nullcontext() as client,
        session(bool(project)) as cache,
        ThreadPoolExecutor(max_workers=workers) as pool,
    ):

        def one(pair):
            row, decision, old = pair
            route = verified(ledger, row, decision)
            item = Item(row["key"], row["passage"])
            record = {"key": item.key, "route": route, "screen": decision["request"]}
            if "checked" in old:
                old_card = Card.model_validate(old["checked"])
                record["paired_quick"] = atomic.critique(cache, item, old_card, "quick")
                record["paired_reason"] = atomic.critique(cache, item, old_card, "reason")
            if route != "prioritize":
                return {**record, "outcome": "not-priority"}
            return {**record, **atomic_pass(ledger, client, cache, item, both=True)}

        for result in pool.map(one, inputs):
            results.append(result)
            histogram[result["outcome"]] += 1
            if project and len(results) % 120 == 0:
                print(
                    len(results),
                    round(time.monotonic() - started, 1),
                    dict(histogram),
                    cache.summary(),
                    flush=True,
                )
    out = PRIVATE / "short-trial.jsonl"
    save(out, results)
    print(file_hash(out), dict(histogram), cache.summary())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--live-project")
    cli.add_argument("--workers", type=int, choices=range(1, 61), default=16)
    args = cli.parse_args()
    run(args.live_project, args.workers)
