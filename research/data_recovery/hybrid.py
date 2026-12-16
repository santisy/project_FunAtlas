"""Run an authenticated Decisions → Flash → Decisions → Flash data pass."""

import argparse
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from itertools import batched

from scripts.studio.field.decision_cloud import CloudError, Decisions
from scripts.studio.field.decision_ledger import Ledger

from . import fidelity, specific
from .cards import Card
from .decision_pass import PRIVATE, load
from .queue import file_hash
from .reading import Item
from .receipts import session
from .routing import register, verified
from .run import read_lines, save


def check_claim(ledger, client, item, card):
    for attempt in range(5):
        try:
            return fidelity.check(ledger, client, item, card)
        except CloudError as error:
            if error.code not in (401, 429, 500, 502, 503, 504) or attempt == 4:
                raise
            time.sleep(2**attempt)


def process(ledger, client, cache, row, screen, *, control=False):
    route = verified(ledger, row, screen)
    item = Item(row["key"], row["passage"])
    result = {"key": item.key, "screen": screen["request"], "route": route}
    if route == "hold" or (route == "defer" and not control):
        return {**result, "outcome": route}
    draft = specific.draft(cache, item)
    result.update(draft)
    if "proposal" not in draft:
        return {**result, "outcome": draft["draft"]}
    card = Card.model_validate(draft["proposal"])
    check = check_claim(ledger, client, item, card)
    result["independent"] = check
    status = specific.gate(check["scores"])
    if status != "review":
        return {**result, "outcome": status}
    review = specific.critique(cache, item, card)
    result.update(review)
    result["outcome"] = review["verdict"]
    if review["verdict"] == "supported":
        checked = specific.trim(card, check["scores"], review["index"])
        checked.check(item)
        result["checked"] = checked.model_dump()
    return result


def run(ledger, client, cache, records, workers, *, control=False):
    outcomes = Counter()
    data = []
    start = time.monotonic()

    def one(pair):
        row, decision = pair
        return process(ledger, client, cache, row, decision, control=control)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        for chunk in batched(records, 4 * workers):
            items = list(pool.map(one, chunk))
            data.extend(items)
            outcomes.update(r["outcome"] for r in items)
            if cache.meter:
                print(
                    len(data),
                    round(time.monotonic() - start, 2),
                    dict(outcomes),
                    cache.summary(),
                    flush=True,
                )
    return data


def control(source, project, workers):
    register()
    records = list(load(source))
    decisions = list(read_lines(PRIVATE / f"decision-{source}.jsonl"))
    if len(records) != len(decisions) or len(records) != {"study": 720, "confirm": 1080}[source]:
        raise ValueError("Partial diagnostic set")
    ledger = Ledger()
    with (
        Decisions(project) if project else nullcontext() as client,
        session(bool(project)) as cache,
    ):
        results = run(
            ledger, client, cache, zip(records, decisions, strict=True), workers, control=True
        )
    output = PRIVATE / f"specific-{source}.jsonl"
    save(output, results)
    print(
        file_hash(output),
        Counter(r["outcome"] for r in results),
        cache.summary(),
        sum(r.get("independent", {}).get("tokens", 0) for r in results),
        flush=True,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", choices=("study", "confirm"))
    cli.add_argument("--live-project")
    cli.add_argument("--workers", type=int, choices=range(1, 65), default=12)
    args = cli.parse_args()
    control(args.source, args.live_project, args.workers)
