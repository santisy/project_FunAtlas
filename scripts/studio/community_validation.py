"""Check released validation ledgers and reproduce their audit tables using only the TSV."""

import argparse
import csv
import io
import json
import re
from collections import defaultdict
from hashlib import sha256
from pathlib import Path

FIDELITY = ("support", "scope", "subject", "nuance")
PLAYER = ("mechanic", "condition", "response", "stance")
CHANGE = ("phase", "operator")
CLASSIFICATION = ("kind", "topic", *CHANGE)
ATTACHED = (*PLAYER, *CLASSIFICATION)
CHECKS = (*FIDELITY, "useful", *ATTACHED)
DERIVED = {"statement": FIDELITY, "classification": CLASSIFICATION, "attachments": ATTACHED}
PREVIOUS_SEED = "funatlas-v04-validation-02/"
ADMISSION_SEED = "funatlas-v04-admission-validation-03/"
CASUAL_SEED = "funatlas-v04-casual-validation-01/"
GENRES = ("puzzle", "management", "idle", "arcade", "tabletop")
Row = dict[str, str]


def check_row(row: Row) -> None:
    key = row["key"]
    if not re.fullmatch(r"[a-z0-9-]+-[a-f0-9]{10}", key):
        raise ValueError("Invalid observation key")
    if not row["reason"].strip() or not row["reason"].isprintable():
        raise ValueError(f"Missing or malformed rationale for {key}")
    if "app" in row and not re.fullmatch(r"[1-9][0-9]*", row["app"]):
        raise ValueError(f"Invalid AppID for {key}")
    patch = row["stratum"] == "patch"
    for field in CHECKS:
        allowed = {"ok", "fail"}
        if field in (PLAYER if patch else CHANGE):
            allowed = {"na"}
        elif field in ("condition", "response", "stance"):
            allowed.add("na")
        if row[field] not in allowed:
            raise ValueError(f"Invalid {field} availability for {key}")
    failures = {field for field in CHECKS if row[field] == "fail"}
    for name, fields in DERIVED.items():
        expected = "fail" if failures.intersection(fields) else "ok"
        if row[name] != expected:
            raise ValueError(f"Inconsistent {name} for {key}")
    if row["decision"] != ("hold" if failures else "pass"):
        raise ValueError(f"Inconsistent decision for {key}")
    issues = [] if row["concern"] == "none" else row["concern"].split(",")
    if set(issues) != failures or len(issues) != len(failures):
        raise ValueError(f"Inconsistent concerns for {key}")


def summarize(rows: list[Row]) -> dict:
    return {
        "selected": len(rows),
        "games": len({r.get("app", r["key"].rsplit("-", 2)[0]) for r in rows}),
        "source_keys": len({r["key"].rsplit("-", 1)[0] for r in rows}),
        "passes": sum(r["decision"] == "pass" for r in rows),
        "holds": sum(r["decision"] == "hold" for r in rows),
        "faithful_and_useful": sum(r["statement"] == r["useful"] == "ok" for r in rows),
        "held_for_attachment_only": sum(
            r["statement"] == r["useful"] == "ok" and r["attachments"] == "fail" for r in rows
        ),
        "without_assessable_attachments": sum(
            all(r[field] == "na" for field in ATTACHED) for r in rows
        ),
        "fields": {
            field: {
                "ok": sum(r[field] == "ok" for r in rows),
                "available": sum(r[field] != "na" for r in rows),
            }
            for field in (*CHECKS, *DERIVED)
        },
    }


def check_cell(rows: list[Row], seed: str, quota: int) -> dict:
    sizes = {(int(r["pool_size"]), int(r.get("input_size", r["pool_size"]))) for r in rows}
    if len(sizes) != 1:
        raise ValueError("Changing pool size")
    eligible, initial = sizes.pop()
    if not 0 < eligible <= initial or len(rows) != min(quota, eligible):
        raise ValueError("Unexpected cell size")
    # The blind source pool is private. These checks only establish the relative
    # ordering and consistency of the keys present in the published ledger.
    ranks = sorted((int(row["rank"]), row["key"]) for row in rows)
    positions = [rank for rank, _ in ranks]
    if len(set(positions)) != len(rows) or not 1 <= min(positions) <= max(positions) <= eligible:
        raise ValueError("Invalid rank")
    keys = [key for _, key in ranks]
    if keys != sorted(keys, key=lambda key: (sha256((seed + key).encode()).digest(), key)):
        raise ValueError("Ranks disagree with seeded order")
    summary = summarize(rows)
    if "input_size" in rows[0]:
        summary.update(input_size=initial, excluded=initial - eligible)
    summary["pool_size"] = eligible
    return summary


def audit(raw: bytes, expected_hash: str | None = None) -> dict:
    digest = sha256(raw).hexdigest()
    if expected_hash is not None and expected_hash != digest:
        raise ValueError("Ledger digest mismatch")
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8")), delimiter="\t")
    required = {
        "key",
        "rank",
        "stratum",
        "pool_size",
        "seed",
        "decision",
        "concern",
        "reason",
        *CHECKS,
        *DERIVED,
    }
    headers = reader.fieldnames or []
    if not required.issubset(headers) or len(set(headers)) != len(headers):
        raise ValueError("Invalid ledger columns")
    rows = list(reader)
    if not rows or any(None in r or None in r.values() for r in rows):
        raise ValueError("Empty or malformed ledger")
    seed = rows[0]["seed"]
    if seed not in {PREVIOUS_SEED, ADMISSION_SEED, CASUAL_SEED} or any(
        r["seed"] != seed for r in rows
    ):
        raise ValueError("Unexpected sampling seed")
    casual = seed == CASUAL_SEED
    if seed != PREVIOUS_SEED and not {"app", "input_size"}.issubset(headers):
        raise ValueError("Expected game and original pool metadata")
    if casual != ("genre" in headers):
        raise ValueError("Inconsistent genre schema")
    if len({r["key"] for r in rows}) != len(rows):
        raise ValueError("Reused observation")
    if seed == ADMISSION_SEED and len({r["key"].rsplit("-", 1)[0] for r in rows}) != len(rows):
        raise ValueError("Reused admission source")
    quotas = (
        {"en": 8, "zh": 8, "patch": 4}
        if casual
        else dict.fromkeys(("en", "zh", "patch", "forum"), 24)
    )
    genres = GENRES if casual else ("deckbuilder",)
    cells = defaultdict(list)
    for row in rows:
        check_row(row)
        cells[row.get("genre", "deckbuilder"), row["stratum"]].append(row)
    if set(cells) != {(g, s) for g in genres for s in quotas}:
        raise ValueError("Unexpected or missing sampling cell")
    summaries = {
        f"{g}/{s}": check_cell(cells[g, s], seed, quota)
        for g in genres
        for s, quota in quotas.items()
    }
    overall = summarize(rows)
    for field in ("pool_size", "input_size", "excluded"):
        if field in rows[0] or (field == "excluded" and "input_size" in rows[0]):
            overall[field] = sum(cell[field] for cell in summaries.values())
    return {
        "sha256": digest,
        "seed": seed,
        "overall": overall,
        "cells": summaries,
        "genres": {g: summarize([r for r in rows if r["genre"] == g]) for g in genres}
        if casual
        else {},
        "channels": {s: summarize([r for r in rows if r["stratum"] == s]) for s in quotas}
        if casual
        else {},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ledger", type=Path)
    parser.add_argument("--sha256", help="Expected SHA-256 of the published table")
    args = parser.parse_args()
    try:
        summary = audit(args.ledger.read_bytes(), args.sha256)
    except (ValueError, OSError, csv.Error) as error:
        parser.error(str(error))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
