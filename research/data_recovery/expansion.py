"""Select disjoint, replayable work from verified inventories. No model or HTTP calls."""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from research.label_recovery.panel import same_or_new

from . import constraint_trial, precision_trial
from . import inventory as sources
from .decision_pass import PRIVATE
from .queue import PARENT, file_hash
from .receipts import canonical, digest, private_root
from .restore import FOLDER

# Inclusive, disjoint inventory positions. The last part of a pool has no upper cap.
SEGMENTS = {
    "coverage": {"fresh": (1, 40000), "extension": (1, 26000), "recover": (1, None)},
    "depth": {"fresh": (40001, None), "extension": (26001, 90000)},
    "tail": {"extension": (90001, None)},
    "earlier": {"older": (1, None)},
}
HOLDOUTS = (*constraint_trial.PREVIOUS, constraint_trial)
WIDTH = 512
PUBLIC = FOLDER / "expansion"
LOCAL = PRIVATE / "expansion"
KINDS = ("priority", "control")


def folder(wave, kind):
    if wave not in SEGMENTS or kind not in KINDS:
        raise ValueError("Unknown batch")
    private_root(PRIVATE)
    private_root(LOCAL)
    dest = LOCAL / (wave + "-" + kind)
    private_root(dest)
    return dest


def exclusions():
    docs = precision_trial.previous(HOLDOUTS)
    if len(docs) != 8280:
        raise ValueError("Incomplete source exclusions")
    return docs


def verified_range(wave):
    older = wave == "earlier"
    manifest = sources.OLDER_MANIFEST if older else sources.MANIFEST
    plan = json.loads(manifest.read_bytes())
    if plan["routing"] != file_hash(sources.PUBLIC / "thresholds.json"):
        raise ValueError("Changed decision thresholds")
    sources.register()
    with sources.inventory(older=older) as db:
        for pool, (first, end) in SEGMENTS[wave].items():
            details = plan["queues"][pool]
            path = sources.data_path(pool)
            if details["parent"] != PARENT or details["queue"] != file_hash(path):
                raise ValueError("Input archive mismatch")
            last = end or details["eligible"]
            if last < first or last > details["eligible"]:
                raise ValueError("Incomplete source inventory")
            rows = db.execute(
                "SELECT * FROM inputs WHERE pool=? AND ordinal BETWEEN ? AND ? ORDER BY ordinal",
                (pool, first, last),
            )
            for ordinal, row in zip(range(first, last + 1), rows, strict=True):
                if row["ordinal"] != ordinal or not row["route"] or not row["response"]:
                    raise ValueError("Unscored or lost input")
                yield row


def classify(rows, excluded):
    pools = defaultdict(Counter)
    candidates = defaultdict(list)
    for row in rows:
        state = row["route"]
        if state not in ("prioritize", "retain", "audit", "defer", "hold"):
            raise ValueError("Unknown routing disposition")
        if row["cohort"] != "candidate":
            state = "study"
        elif row["document"] in excluded:
            state = "trial"
        pools[row["pool"]][state] += 1
        if state in ("prioritize", "retain", "audit"):
            candidates[row["app"]].append(row)
    groups = {k: {} for k in KINDS}
    for app, records in candidates.items():
        records.sort(key=lambda r: (-r["useful"], r["rank"], r["document"]))
        primary = [r for r in records if r["route"] == "prioritize"]
        control = [r for r in records if r["route"] == "audit"]
        if primary:
            groups["priority"][app] = primary
        if not primary:
            control.extend([r for r in records if r["route"] == "retain"][:1])
        if control:
            groups["control"][app] = control
    return groups, pools


def ordered(titles):
    queue = []
    for app, records in titles.items():
        for i, row in enumerate(records):
            if row["app"] != app or row["depth"] != records[0]["depth"]:
                raise ValueError("Changed title identity or depth")
            queue.append(((i, row["depth"], len(records), app), row))
    return [r for _, r in sorted(queue, key=lambda pair: pair[0])]


def identity(row):
    return [
        row[k]
        for k in (
            "pool",
            "ordinal",
            "item",
            "app",
            "document",
            "span",
            "request",
            "response",
            "route",
            "checksum",
        )
    ]


def stats(rows):
    keys = {r["item"] for r in rows}
    if len(rows) != len(keys) or len({r["document"] for r in rows}) != len(rows):
        raise ValueError("Repeated item or document")
    return dict(
        count=len(rows),
        games=len({r["app"] for r in rows}),
        zero=len({r["app"] for r in rows if r["depth"] == 0}),
        pools=dict(Counter(r["pool"] for r in rows)),
        routes=dict(Counter(r["route"] for r in rows)),
        languages=dict(Counter(r["language"] for r in rows)),
        cohorts=dict(Counter(r["genre"] for r in rows)),
        sha256=digest(b"".join(canonical(identity(r)) + b"\n" for r in rows)),
    )


def prepare(wave, *, write=False):
    if wave not in SEGMENTS:
        raise ValueError("Invalid work batch")
    selections, counts = classify(verified_range(wave), exclusions())
    groups = {k: ordered(v) for k, v in selections.items()}
    info = dict(
        parent=PARENT,
        inventory=file_hash(sources.OLDER_MANIFEST if wave == "earlier" else sources.MANIFEST),
        method=file_hash(Path(__file__)),
        protocol=file_hash(FOLDER / "expansion-plan.md"),
        width=WIDTH,
        audits={m.SEAL.name: file_hash(m.SEAL) for m in HOLDOUTS},
        range=SEGMENTS[wave],
        per_pool=dict(counts),
        groups={k: stats(v) for k, v in groups.items()},
    )
    raw = canonical(info) + b"\n"
    target = PUBLIC / (wave + ".json")
    if write:
        PUBLIC.mkdir(exist_ok=True)
        same_or_new(target, raw)
    if target.read_bytes() != raw:
        raise ValueError("Changed batch")
    return groups, info


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("wave", choices=SEGMENTS)
    cli.add_argument("--write", action="store_true")
    args = cli.parse_args()
    groups, report = prepare(args.wave, write=args.write)
    print(args.wave, report["per_pool"])
    for k, v in report["groups"].items():
        print(k, v)
