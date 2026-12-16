"""Apply the identical final Flash check even when the independent indexer rejects the record."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from . import atomic, clauses
from .cards import Card
from .decision_pass import PRIVATE, load
from .matched import TRACE
from .queue import file_hash
from .reading import Item
from .receipts import session
from .run import read_lines, save

CONTROL = PRIVATE / "flash-control.jsonl"


def final(cache, item, partial):
    proposal = clauses.draft(cache, item)
    if any(partial.get(k) != v for k, v in proposal.items()):
        raise ValueError("Mismatched writer or control")
    if "proposal" in proposal:
        card = Card.model_validate(proposal["proposal"])
        reply = cache.get("clause-review", clauses.verify_request(item, card))
        verdict = atomic.verdict(reply.content) if reply.finish == "stop" else "truncated"
        proposal.update(
            final_request=reply.input_sha256, outcome="supported" if verdict == "ok" else verdict
        )
        if verdict == "ok":
            proposal["checked"] = card.model_dump()
        if "final_request" in partial and any(partial.get(k) != v for k, v in proposal.items()):
            raise ValueError("Mismatched final verdict")
    else:
        proposal["outcome"] = proposal["draft"]
    return proposal


def run(live, workers):
    screen = list(read_lines(TRACE))
    if len(screen) != 1080 or len({r["key"] for r in screen}) != len(screen):
        raise ValueError("Incomplete index trace")
    results = []
    with session(live) as cache, ThreadPoolExecutor(max_workers=workers) as pool:

        def one(pair):
            source, record = pair
            return final(cache, Item(source["key"], source["passage"]), record)

        for row in pool.map(one, zip(load("confirm"), screen, strict=True)):
            results.append(row)
            if len(results) % 300 == 0:
                print(len(results), cache.summary(), flush=True)
    save(CONTROL, results)
    print(file_hash(CONTROL), Counter(r["outcome"] for r in results), cache.summary())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--live", action="store_true")
    cli.add_argument("--workers", type=int, choices=range(1, 49), default=12)
    args = cli.parse_args()
    run(args.live, args.workers)
