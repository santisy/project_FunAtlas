"""Run the downstream extractor and two checks, retaining each stage of the decision."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from itertools import batched

from .cards import assess, propose
from .decision_pass import PRIVATE, load, verify_policy
from .queue import file_hash
from .reading import Item
from .receipts import session
from .review import judge
from .run import read_lines, save


def extract(cache, item):
    record = propose(cache, item)
    if "proposal" in record:
        record = assess(cache, item, record)
    if "checked" in record:
        author = Item(item.key, item.passage, record["checked"]["statement"])
        check = judge(cache, author, "contrast", "low")
        record.update(verdict=check["verdict"], final_request=check["request"])
    return record


def classify(result):
    return result.get("verdict", result.get("check", result["draft"]))


def pairs(cache, items, workers):
    rows = []
    seen = Counter()
    with ThreadPoolExecutor(max_workers=workers) as pool:

        def process(item):
            return extract(cache, item)

        for batch in batched(items, workers * 3):
            result = list(pool.map(process, batch))
            rows.extend(result)
            seen.update(classify(r) for r in result)
            if cache.meter:
                print("processed", len(rows), dict(seen), cache.summary(), flush=True)
    return rows


def run(cache, workers):
    verify_policy()
    inputs = list(load("study"))
    decisions = list(read_lines(PRIVATE / "decision-study.jsonl"))
    if len(inputs) != 720 or [r["key"] for r in inputs] != [r["key"] for r in decisions]:
        raise ValueError("Expected matched decisions")
    eligible = [
        Item(r["key"], r["passage"])
        for r, d in zip(inputs, decisions, strict=True)
        if d["action"] in {"prioritize", "retain", "defer"}
    ]
    results = pairs(cache, eligible, workers)
    path = PRIVATE / "paired-study.jsonl"
    save(path, results)
    print(file_hash(path), Counter(classify(r) for r in results), cache.summary())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--workers", type=int, choices=range(1, 49), default=12)
    cli.add_argument("--live", action="store_true")
    args = cli.parse_args()
    with session(args.live) as cache:
        run(cache, args.workers)
