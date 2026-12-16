"""Replay competing writers on the same fixed priority subset. The results are exploratory."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext

from scripts.studio.field.decision_cloud import Decisions
from scripts.studio.field.decision_ledger import Ledger

from . import atomic, blind_index, clauses, specific
from .cards import Card
from .decision_pass import PRIVATE, load
from .queue import file_hash
from .reading import Item
from .receipts import session
from .routing import verified
from .run import read_lines, save


def verdict(scores, card):
    if not scores:
        return "no-scores"
    for name, code, minimum in (
        ("topic", card.topics[0], 0.5),
        ("mode", card.mode, 0.5),
        ("scope", "pass", 0.55),
        ("value", "pass", 0.55),
    ):
        if scores[name][code] < minimum:
            return "low-" + name
    return "review"


def inspect(ledger, client, cache, item, writer=clauses):
    result = writer.draft(cache, item)
    if "proposal" not in result:
        return {**result, "outcome": result["draft"]}
    card = Card.model_validate(result["proposal"])
    result["independent"] = blind_index.read(ledger, client, item, card)
    status = verdict(result["independent"]["scores"], card)
    if status != "review":
        return {**result, "outcome": status}
    reply = cache.get("clause-review", clauses.verify_request(item, card))
    status = atomic.verdict(reply.content) if reply.finish == "stop" else "truncated"
    result.update(outcome=status, final_request=reply.input_sha256)
    if status == "ok":
        result.update(
            outcome="supported",
            checked=card.model_copy(update={"condition": None, "response": None}).model_dump(),
        )
    return result


def dev(project, method, workers):
    ledger = Ledger()
    initial = list(load("confirm"))
    decisions = read_lines(PRIVATE / "decision-confirm.jsonl")
    rows = [
        r
        for r, decision in zip(initial, decisions, strict=True)
        if verified(ledger, r, decision) == "prioritize"
    ]
    if len(rows) != 605:
        raise ValueError("Wrong development subset")
    hist = Counter()
    results = []
    with (
        Decisions(project) if project else nullcontext() as client,
        session(bool(project)) as cache,
        ThreadPoolExecutor(max_workers=workers) as pool,
    ):

        def one(row):
            item = Item(row["key"], row["passage"])
            return inspect(
                ledger, client, cache, item, {"new": clauses, "previous": specific}[method]
            )

        for row in pool.map(one, rows):
            results.append(row)
            hist[row["outcome"]] += 1
            if len(results) % 100 == 0:
                print(len(results), dict(hist), cache.summary(), flush=True)
    target = PRIVATE / f"clauses-{method}.jsonl"
    save(target, results)
    print(file_hash(target), dict(hist), cache.summary())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("method", choices=("new", "previous"))
    cli.add_argument("--live-project")
    cli.add_argument("--workers", type=int, choices=range(1, 49), default=10)
    args = cli.parse_args()
    dev(args.live_project, args.method, args.workers)
