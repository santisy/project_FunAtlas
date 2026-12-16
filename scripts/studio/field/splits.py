"""Replay the entailment checker's recursive batches from the public receipts."""

from collections import Counter
from itertools import batched, islice
from pathlib import Path

from funatlas.studio.billing import SCALE

from .allocation import priced_units
from .audit import lines, require, tsv


def receipt_blocks(root: Path, plans: dict):
    """Read each sample's private-replay order from its block in the public ledger."""
    receipts = lines(root / "receipts.jsonl")
    for plan in plans.values():
        length = plan["receipt_rows"]
        require(type(length) is int and length >= 0, "Invalid receipt block size")
        rows = list(islice(receipts, length))
        found = [r["batch"] for r in rows if "batch" in r]
        require(len(rows) == length and found == plan["batches"], "Misaligned sample receipts")
        yield plan, rows
    require(next(receipts, None) is None, "Unallocated sample receipts")


def visit(group, requests, parents=()):
    """A failed group is followed by both halves, left first. A leaf owns all its votes."""
    item = next(requests, None)
    require(item is not None, "Missing entailment attempt")
    key = item["input_sha256"]
    votes = [r["entailment"] for r in group]
    terminal = [r["verifier"] == key for r in group]
    if any(terminal):
        require(all(terminal), "A terminal check must own the entire group")
        complete = item["finish"] == "stop"
        require(
            all((v != "incomplete") == complete for v in votes),
            "Entailment status disagrees with terminal receipt",
        )
        require(
            len(group) == 1 or set(votes) - {"incomplete", "invalid"},
            "A failed multi-item group must be split",
        )
        yield group, key, parents, True
        return
    require(len(group) > 1, "Unbound single-item entailment receipt")
    yield group, key, parents, False
    half = len(group) // 2
    for chunk in (group[:half], group[half:]):
        yield from visit(chunk, requests, (*parents, key))


def replay(root: Path, plans, calls, verified):
    """Count recovered publications once, retaining all intermediate charges."""
    initial, retries = set(), set()
    recovered, direct = set(), set()
    rows = []
    counts = Counter()
    decisions = tsv(root / "decisions.tsv")
    for plan, receipts in receipt_blocks(root, plans):
        items = list(islice(decisions, plan["candidates"]))
        require(
            len(items) == plan["candidates"]
            and all(int(r["app"]) == plan["app"] and r["stage"] == plan["stage"] for r in items),
            "Misaligned entailment plan",
        )
        requests = (r["entailment"] for r in receipts if "entailment" in r)
        aligned = (r for r in items if r["alignment"] == "ok")
        for group in batched(aligned, 3):
            counts["groups"] += 1
            counts["passages"] += len(group)
            for chunk, key, parents, terminal in visit(group, requests):
                (retries if parents else initial).add(key)
                if not terminal:
                    counts["nested_splits" if parents else "split_groups"] += 1
                    if not parents and calls[key].finish != "stop":
                        counts["truncated_split_groups"] += 1
                    continue
                for item in chunk:
                    published = item["outcome"] == "published"
                    if published:
                        (recovered if parents else direct).add(plan["app"])
                    if not parents:
                        continue
                    counts["retried_passages"] += 1
                    counts["supported_after_retry"] += int(item["entailment"] == "yes")
                    counts["published_after_retry"] += int(published)
                    counts["unresolved_after_retry"] += int(
                        item["entailment"] in {"incomplete", "invalid"}
                    )
                    rows.append(
                        dict(
                            key=item["key"],
                            initial=parents[0],
                            intermediate=parents[1] if len(parents) == 2 else "",
                            terminal=key,
                        )
                    )
        require(next(requests, None) is None, "Unallocated entailment attempt")
    require(next(decisions, None) is None, "Unexpected entailment decisions")
    require(initial | retries == verified, "Unreconciled entailment requests")
    # If a saved response was used for both, a run without retries would still pay for it.
    extra = retries - initial
    return rows, {
        **counts,
        "games_with_recovered_notes": len(recovered),
        "games_only_with_recovered_notes": len(recovered - direct),
        "initial_requests": len(initial),
        "retry_only_requests": len(extra),
        "shared_requests": len(initial & retries),
        "initial_cny": sum(priced_units(calls[k])[1] for k in initial) / SCALE,
        "retry_only_cny": sum(priced_units(calls[k])[1] for k in extra) / SCALE,
    }
