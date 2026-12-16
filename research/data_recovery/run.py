"""Run a bounded batch with replayable per-record outcomes. Offline unless explicitly live."""

import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from itertools import batched
from pathlib import Path

from funatlas.studio.reader import no_duplicates
from research.label_recovery.panel import same_or_new

from .reading import Item, draft, request, resolve, rows
from .receipts import Cache, canonical, private_root


def issue(cache, stage, items, entries=None):
    message = request(stage, items, entries)
    reply = cache.get(stage, message)
    result = rows(reply.content, len(items)) if reply.finish == "stop" else {}
    return reply.input_sha256, [result.get(i, []) for i in range(len(items))]


def process(cache: Cache, group: list[Item], *, check_width=4):
    preserved = bool(group[0].statement)
    if any(bool(i.statement) != preserved for i in group):
        raise ValueError("Cannot mix label repair and new extraction")
    operation = "label" if preserved else "extract"
    writer_id, proposals = issue(cache, operation, group)
    results = []
    valid = []
    for i, (item, raw) in enumerate(zip(group, proposals, strict=True)):
        proposal, state = draft(item, raw)
        result = {
            "key": item.key,
            "op": operation,
            "draft": state,
            "request": writer_id,
            "position": i,
        }
        if proposal is not None:
            result["proposal"] = proposal.model_dump()
            valid.append((i, item, proposal))
        results.append(result)
    for batch in batched(valid, check_width):
        positions, items, entries = zip(*batch, strict=True)
        review, judgments = issue(cache, "review", items, entries)
        challenge, tests = issue(cache, "verify", items, entries)
        for j, pos in enumerate(positions):
            final, why = resolve(items[j], entries[j], judgments[j], tests[j])
            results[pos].update(
                **why, review_request=review, verify_request=challenge, review_position=j
            )
            if final is not None:
                results[pos]["entry"] = final.model_dump()
    return results


def run(cache, items, *, workers: int, draw_width=5, check_width=4):
    if not 1 <= workers <= 40 or not 1 <= draw_width <= 8 or not 1 <= check_width <= 6:
        raise ValueError("Unexpected number of workers or batch size")
    if not items or len({i.key for i in items}) != len(items):
        raise ValueError("Expected distinct inputs")
    results = []

    def task(batch):
        return process(cache, list(batch), check_width=check_width)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        for part in batched(batched(items, draw_width), workers * 3):
            for batch_rows in pool.map(task, part):
                results.extend(batch_rows)
            if len(items) > 400:
                print(
                    "progress",
                    len(results),
                    len(items),
                    sum("entry" in r for r in results),
                    cache.summary(),
                    flush=True,
                )
    return results


def save(path: Path, results):
    private_root(path.parent)
    same_or_new(path, b"".join(canonical(row) + b"\n" for row in results))


def read_lines(path):
    with path.open("rb") as f:
        for line in f:
            yield json.loads(line, object_pairs_hook=no_duplicates)


def summary(results):
    accepted = [r["entry"] for r in results if "entry" in r]
    return {
        "read": len(results),
        "draft": dict(Counter(r["draft"] for r in results)),
        "judge": dict(Counter(r["review"] for r in results if "review" in r)),
        "critic": dict(Counter(r["challenge"] for r in results if "challenge" in r)),
        "accepted": len(accepted),
        "mode": dict(Counter(e["mode"] for e in accepted)),
        "condition": sum(bool(e["condition"]) for e in accepted),
        "response": sum(bool(e["response"]) for e in accepted),
        "both": sum(bool(e["condition"] and e["response"]) for e in accepted),
    }
