"""Recompute the local startup comparison without the SDK, provider or game build."""

import json
from hashlib import sha256
from math import ceil
from pathlib import Path
from statistics import median

PLAN = "593c5af7056174dd75891feaf2c2d99561af4c878e0e7d01da62a05d593f4b82"
QUESTIONS = [
    "Can automatic harvesting leave the player a meaningful choice of what to grow?",
    "When does a card cost increase actually delay an opening combo by one turn?",
    "If a worker leaves, can customers still place an order at the last terminal?",
    "How do players tell whether a route has enough fuel to reach a destination?",
    "How can I make the effect of a puzzle move clear before the player commits?",
]
QUESTIONS.append(QUESTIONS[0])


def checksum(obj):
    return sha256(
        json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def require(ok):
    if not ok:
        raise ValueError("Invalid lookup timing record")


def summarize(data):
    def positive(n):
        return type(n) is int and n > 0

    require(
        data["plan"] == PLAN
        and data["unit"] == "ns"
        and data["scope"] == "new-stdio-processes"
        and data["questions"] == QUESTIONS
        and positive(data["prepare_ns"])
        and positive(data["nbytes"])
    )
    trials = data["trials"]
    require(len(trials) == 10)
    expected = trials[0]["responses"]
    counts = trials[0]["counts"]
    require(
        len(expected) == len(counts) == len(QUESTIONS)
        and all(len(s) == 64 and bytes.fromhex(s) for s in expected)
        and all(positive(v) and v <= 12 for v in counts)
        and expected[0] == expected[-1]
        and counts[0] == counts[-1]
    )
    totals = {"prepared": [], "full": []}
    for i, row in enumerate(trials):
        mode = row["mode"]
        require(
            mode == ("full" if i % 4 in (0, 3) else "prepared")
            and row["responses"] == expected
            and row["counts"] == counts
            and len(row["query_ns"]) == len(QUESTIONS)
            and positive(row["list_ns"])
            and all(positive(v) for v in row["query_ns"])
        )
        totals[mode].append(row["list_ns"] + row["query_ns"][0])
    change = [a - b for a, b in zip(totals["full"], totals["prepared"], strict=True)]
    saving = median(change)
    summary = {}
    for mode, times in totals.items():
        rows = [r for r in trials if r["mode"] == mode]
        summary[mode] = dict(
            listed_ns=median(r["list_ns"] for r in rows),
            first_ns=median(r["query_ns"][0] for r in rows),
            total_ns=median(times),
            later_ns=median(t for r in rows for t in r["query_ns"][1:]),
        )
    reduction = saving / summary["full"]["total_ns"]
    return dict(
        **summary,
        paired_ns=change,
        median_saving_ns=saving,
        relative=reduction,
        break_even=ceil(data["prepare_ns"] / saving) if saving > 0 else None,
        time_passed=min(change) > 0 and reduction >= 0.5,
    )


def validate(load):
    times = load("lookup-time")
    dev = load("lookup-development")
    pairs = load("lookup-parity")
    require(
        summarize(dev) == dev["summary"]
        and dev["projection"] != times["projection"]
        and dev["trials"][0]["responses"] == times["trials"][0]["responses"]
    )
    plan = Path(__file__).with_name("startup-plan.md")
    require(sha256(plan.read_bytes()).hexdigest() == PLAN)
    result = summarize(times)
    require(times["summary"] == result and times["projection"] == pairs["projection"])
    require(
        pairs["opened"] == 18924
        and pairs["excluded"] == 473
        and pairs["connections"] == 140
        and pairs["queries"] == 265
        and pairs["withdrawals"] == 48
        and pairs["context"] == 24
        and pairs["empty"] >= 1
    )
    for name, stats in pairs["mcp"].items():
        rows = load("mcp-" + name)
        encoded = json.dumps(
            rows, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        ).encode()
        require(
            stats["calls"] == len(rows)
            and stats["responses"] == sha256(encoded).hexdigest()
            and stats["refusals"] == sum(bool(r["result"].get("error")) for r in rows)
        )
    require(set(pairs["mcp"]) == {"lexical", "linked"})
    return result["time_passed"]
