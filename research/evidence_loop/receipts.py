"""Reconcile study calls to the operator ledger. Release token counts and one-way digests only."""

import argparse
import hashlib
import json
import math
import re
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

from funatlas.flash import MODEL, Completion
from funatlas.studio.billing import FINGERPRINT, SCALE, charged, peak_units
from funatlas.studio.design_model import METER

from .editions import HERE, write_or_verify
from .meter import CAP, PREFIX, read
from .propose import file_hash, same

ROOT = Path(".cache/v05")
ROWS = HERE / "calls.jsonl"
TOTALS = HERE / "usage.json"
LINK = (
    "stage",
    "input_sha256",
    "units",
    "model",
    "fingerprint",
    "prompt",
    "cached",
    "generated",
    "ms",
    "finish",
)
PRICE = {"prompt": 200, "cached": 4, "generated": 800, "units_per_cny": SCALE}


def hash_bytes(raw):
    return hashlib.sha256(raw).hexdigest()


def identify(path):
    group, category, *parts = path.relative_to(ROOT).parts
    section = group + "/" + category
    question = next((p for p in parts if re.fullmatch("[mhjk][0-9]{2}", p)), None)
    if not question and section == "dev/agency" and parts[0].isdigit():
        question = f"d{int(parts[0]) + 1:02}"
    return section, question


def ledger(path=METER):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        rows = db.execute(
            "SELECT stage, digest, amount, model, fingerprint, prompt, cached, generated, ms, "
            "finish FROM requests WHERE stage GLOB ?",
            (PREFIX + "*",),
        )
        return Counter(rows)


def reconcile():
    verified = []
    for path in sorted(ROOT.rglob("[0-9][0-9].json")):
        item = read(path)
        answer = Completion.model_validate(item["reply"])
        group, case = identify(path)
        verified.append(
            {
                "group": group,
                "case": case,
                "stage": PREFIX + item["label"],
                "input_sha256": answer.input_sha256,
                "output_sha256": hash_bytes(answer.content.encode()),
                "units": charged(answer),
                "model": answer.model,
                "fingerprint": answer.fingerprint,
                "prompt": answer.usage.prompt_tokens,
                "cached": answer.usage.prompt_cache_hit_tokens,
                "generated": answer.usage.completion_tokens,
                "ms": answer.ms,
                "finish": answer.finish,
            }
        )
    balance = Counter(tuple(item[k] for k in LINK) for item in verified)
    for pending in read(HERE / "request-failures.json")["without_usage_receipt"]:
        balance[
            (PREFIX + pending["label"], pending["input_sha256"], pending["reserved"], *([None] * 7))
        ] += 1
    journal = ledger()
    if journal != balance:
        raise ValueError(
            f"Meter mismatch. Extra {sum((journal - balance).values())}, missing {sum((balance - journal).values())}"
        )
    return verified


def aggregate(items):
    if not items:
        raise ValueError("No metered requests")
    counter = Counter()
    durations = []
    for item in items:
        if (
            item["model"] != MODEL
            or item["fingerprint"] != FINGERPRINT
            or item["units"] != peak_units(item["prompt"], item["cached"], item["generated"])
            or not item["stage"].startswith(PREFIX)
            or not math.isfinite(item["ms"])
            or item["ms"] < 0
            or any(
                not re.fullmatch("[0-9a-f]{64}", item[k]) for k in ("input_sha256", "output_sha256")
            )
        ):
            raise ValueError("Bad request accounting")
        counter.update({k: item[k] for k in ("prompt", "cached", "generated", "units")})
        durations.append(item["ms"])
    durations.sort()
    return {
        **counter,
        "calls": len(items),
        "peak_cny": counter["units"] / SCALE,
        "hit_share": round(counter["cached"] / max(1, counter["prompt"]), 6),
        "duration_ms": {
            f"p{p}": round(durations[math.ceil(len(durations) * p / 100) - 1], 2) for p in (50, 95)
        },
        "finish": dict(Counter(item["finish"] for item in items)),
    }


def totals(items):
    reservations = read(HERE / "request-failures.json")["without_usage_receipt"]
    reserve = sum(r["reserved"] for r in reservations)
    total = aggregate(items)
    cap_used = total["units"] + reserve
    if cap_used > CAP or {r["input_sha256"] for r in reservations} & {
        r["input_sha256"] for r in items
    }:
        raise ValueError("Uncertain request reused or study limit exceeded")
    sections = defaultdict(list)
    stages = defaultdict(list)
    for r in items:
        sections[r["group"]].append(r)
        stages[r["stage"]].append(r)
    return {
        "unit_prices": PRICE,
        "usage": total,
        "unreconciled": len(reservations),
        "reserved_cny": reserve / SCALE,
        "committed_cny": cap_used / SCALE,
        "cap_cny": CAP / SCALE,
        "by_group": {k: aggregate(v) for k, v in sorted(sections.items())},
        "by_stage": {k: aggregate(v) for k, v in sorted(stages.items())},
    }


def verify(record=False, private=False):
    if private or record:
        items = reconcile()
        text = "".join(json.dumps(r, separators=(",", ":")) + "\n" for r in items)
        write_or_verify(ROWS, text.encode(), record)
    items = [json.loads(line) for line in ROWS.read_bytes().splitlines()]
    report = {"sha256": file_hash(ROWS), **totals(items)}
    same(TOTALS, report, record)
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--check-ledger", action="store_true")
    mode.add_argument("--record", action="store_true")
    mode.add_argument("--private", action="store_true")
    args = cli.parse_args()
    result = totals(reconcile()) if args.check_ledger else verify(args.record, args.private)
    print(result["usage"])
    print("Unsettled", result["unreconciled"], "committed", result["committed_cny"])
