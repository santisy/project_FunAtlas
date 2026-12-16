"""Replay the eight completed claim checks on the fixed two-reader panel offline."""

import json
from collections import Counter
from itertools import batched

from research.label_recovery.panel import (
    CASE,
    CONTROL,
    HERE,
    PRIVATE,
    check,
    digest,
    order,
    same_or_new,
)
from research.label_recovery.population import LINKAGE, PANEL, public_json
from research.label_recovery.readers import concordance
from research.label_recovery.score import ENDPOINTS, parse_ratings

from . import grounding, review
from .reading import Item
from .receipts import DB, SCALE, Cache, canonical
from .restore import FOLDER
from .run import process

AGREEMENT = "19cc330bdff46532350f9f1fd596862c53ca6e7d6743156c32a97b90d65c2bc1"
LABELS = "calibration-5-4"
TRIALS = (
    LABELS,
    "witness-1-quick",
    "witness-1-reason",
    "witness-4-reason",
    "contrast-off",
    "contrast-low",
    "strict-off",
    "strict-low",
)
FAILURES = {
    "schema",
    "invalid",
    "invalid-field",
    "anchor",
    "incomplete",
    "truncated",
    "inconsistent",
}


def sealed(path, expected):
    raw = path.read_bytes()
    check(digest(raw) == expected, "Changed panel or readings")
    return raw


def panel():
    items = [
        Item(r["id"], r["passage"], r["statement"])
        for r in map(json.loads, sealed(PRIVATE / "panel.jsonl", PANEL).splitlines())
    ]
    links = list(map(json.loads, sealed(PRIVATE / "linkage.jsonl", LINKAGE).splitlines()))
    by_id = {item.key: item for item in items}
    check(len(by_id) == len(items) == len(links) == 120, "Unexpected panel size")
    check({r["id"] for r in links} == by_id.keys(), "Unpaired panel")
    for row in links:
        check(
            row["id"] == order("id", row["key"])[0][:16]
            and digest(by_id[row["id"]].passage.encode()) == row["span_sha256"],
            "Changed passage or statement binding",
        )
    agreement = json.loads(sealed(HERE / "agreement.json", AGREEMENT))
    first, second = [
        parse_ratings(
            sealed(HERE / name, agreement["public_ratings"][name]["sha256"]), by_id.keys()
        )
        for name in ("ratings.tsv", "reader-b.tsv")
    ]
    votes = {k: (first[k], second[k]) for k in by_id}
    groups = {"all": set(votes)}
    for name, outcome in (("unresolved", CASE), ("published", CONTROL)):
        groups[name] = {r["id"] for r in links if r["outcome"] == outcome}
    for name, ids in groups.items():
        for i, endpoint in enumerate(ENDPOINTS):
            check(
                concordance((first[k][i], second[k][i]) for k in ids)
                == agreement["agreement"][name][endpoint],
                "Reader agreement changed",
            )
    return items, votes, groups


def replay(cache, items, trial):
    check(trial in TRIALS, "Unknown trial")
    if trial == LABELS:
        return [
            r for batch in batched(items, 5) for r in process(cache, list(batch), check_width=4)
        ]
    if trial.startswith("witness-"):
        _, width, effort = trial.split("-")
        return [
            r
            for batch in batched(items, int(width))
            for r in grounding.evaluate(cache, batch, effort == "reason")
        ]
    style, effort = trial.split("-")
    return [review.judge(cache, item, style, effort) for item in items]


def verify(rows, items, raw, calls):
    """Rebind every field, proof, request and batch position before counting anything."""
    check([r["key"] for r in rows] == [i.key for i in items], "Panel order changed")
    check(b"".join(canonical(r) + b"\n" for r in rows) == raw, "Trial differs from replay")
    requests = {
        r[k] for r in rows for k in ("request", "review_request", "verify_request") if k in r
    }
    check(requests == calls.keys(), "Unmatched receipt")
    for item, row in zip(items, rows, strict=True):
        spans = [row["witness"]] if "witness" in row else row.get("proof", [])
        expected = 1 if "entry" in row else 2 if row.get("verdict") == "ok" else 0
        check(len(spans) == expected, "Wrong witness count")
        source = item.passage.encode()
        for span in spans:
            a, b = span["start"], span["end"]
            check(0 <= a < b <= len(source) and digest(source[a:b]) == span["sha256"], "Bad span")


def counts(votes, ids):
    joint = Counter((votes[k][0][0], votes[k][1][0]) for k in ids)
    return dict(
        n=len(ids),
        both_yes=joint[1, 1],
        primary_only=joint[1, 0],
        secondary_only=joint[0, 1],
        both_no=joint[0, 0],
        both_no_support=sum(not (votes[k][0][1] or votes[k][1][1]) for k in ids),
        both_no_utility=sum(not (votes[k][0][2] or votes[k][1][2]) for k in ids),
    )


def summarize(rows, votes, groups):
    check(len(rows) == len(votes) and {r["key"] for r in rows} == votes.keys(), "Unpaired trial")
    passed, failures, reasons = set(), set(), Counter()
    for row in rows:
        if "entry" in row or row.get("verdict") in {"ok", "supported"}:
            passed.add(row["key"])
            continue
        reason = row.get("verdict") or row.get("review") or row["draft"]
        if reason == "ok":
            reason = row["challenge"]
        reasons[reason] += 1
        if reason in FAILURES:
            failures.add(row["key"])
    return {
        "passed": counts(votes, passed),
        "passed_unresolved": counts(votes, passed & groups["unresolved"]),
        "technical_failures": counts(votes, failures),
        "withheld_reasons": dict(reasons),
    }


def build():
    items, votes, groups = panel()
    check(DB.is_file(), "Offline receipts required")
    trials, seen = {}, set()
    units = 0
    for name in TRIALS:
        cache = Cache()  # No meter. Queries only the reconstructed request digests in mode=ro.
        rows = replay(cache, items, name)
        raw = (DB.parent / f"{name}.jsonl").read_bytes()
        verify(rows, items, raw, cache.calls)
        check(seen.isdisjoint(cache.calls), "Overlapping trial receipts")
        seen.update(cache.calls)
        units += sum(amount for _, amount, _ in cache.calls.values())
        stats = summarize(rows, votes, groups)
        if name == LABELS:
            proposals = [r for r in rows if "proposal" in r]
            stats["proposed"] = counts(votes, {r["key"] for r in proposals})
            stats["challenge_ok"] = sum(r["challenge"] == "ok" for r in proposals)
            stats["passed_with_both_fields"] = sum(
                bool(r["entry"]["condition"] and r["entry"]["response"])
                for r in rows
                if "entry" in r
            )
        trials[name] = dict(**stats, receipts=cache.summary(), file_sha256=digest(raw))
    return dict(
        panel={name: counts(votes, ids) for name, ids in groups.items()},
        trials=trials,
        receipts=dict(distinct=len(seen), estimated_cny=units / SCALE),
    )


if __name__ == "__main__":
    result = public_json(build())
    same_or_new(FOLDER / "calibration-results.json", result)
    print("Verified calibration report", digest(result))
