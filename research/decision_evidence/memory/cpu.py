"""Time local replay search on the primary order. Measurements vary across runs."""

from __future__ import annotations

import argparse
import json
import sys
from itertools import batched
from platform import python_version
from statistics import median
from time import process_time_ns

from ..secondary import digest, file_hash, require
from .stream import BLOCK, HERE, PRIORITIES, SEEDS, TARGET, corpus, order, solve

PLAN = "b898fe6ed580de4d3ded50028af69d1c37b6e320872d38329e9be6464824c610"
COST = TARGET.with_name("repeat-cost.json")
ARMS = ("isolated", "retained")


def measure(games, priority, repeat):
    counts = {key: dict(cpu_ns=0, extra=0, proved=0, peak_ends=0) for key in ARMS}
    index = 0
    for leaves, _, _, play, _ in games.values():
        for batch in batched(order(leaves, SEEDS[0]), BLOCK):
            bank = {}
            for path in batch:
                index += 1
                item = leaves[path]
                for key in ARMS if (repeat + index) % 2 else reversed(ARMS):
                    row = counts[key]
                    keep = key == "retained"
                    t = process_time_ns()
                    result = None
                    if not item.won:
                        result = solve(item, priority, play, bank.values() if keep else ())
                    if keep:
                        bank[item.path] = item
                        if result:
                            bank.update((r.path, r) for r in result.tries)
                    took = process_time_ns() - t
                    row["cpu_ns"] += took
                    if result:
                        row["extra"] += len(result.tries)
                        row["proved"] += int(result.proved)
                    if keep:
                        row["peak_ends"] = max(row["peak_ends"], len(bank))
    return counts


def account(rows, group):
    times = []
    for pair in rows:
        for key, v in pair.items():
            want = group["counts"]["all"][key]
            peak = max(b["unique"] for game in group["games"].values() for b in game["blocks"])
            require(
                v["peak_ends"] == (peak if key == "retained" else 0) and v["cpu_ns"] > 0,
                "CPU sample",
            )
            require(v["proved"] == want["proofs"][-1] and v["extra"] == want["cost"], "Study drift")
        saved = pair["isolated"]["extra"] - pair["retained"]["extra"]
        times.append((pair["retained"]["cpu_ns"] - pair["isolated"]["cpu_ns"]) / saved)
    return dict(rows=rows, median_extra_ns_per_saved_run=round(median(times)))


def validate(record, data):
    require(
        file_hash(HERE / "cpu.md") == record["plan"] == PLAN and record["source"] == digest(data),
        "Timing source",
    )
    require(set(record["profiles"]) == set(PRIORITIES), "Missing timing")
    for p, summary in record["profiles"].items():
        rows = summary["rows"]
        require(len(rows) == 3 and all(set(v) == set(ARMS) for v in rows), "Repetitions")
        require(account(rows, data["series"][f"{SEEDS[0]}-{p}"]) == summary, "Timing accumulation")
    return len(record["profiles"]) * 3


def run():
    data = json.loads(TARGET.read_bytes())
    games = dict(corpus())
    groups = {}
    for p in PRIORITIES:
        rows = []
        for i in range(3):
            rows.append(measure(games, p, i))
            print(p, i, [rows[-1][k]["cpu_ns"] / 1e9 for k in ARMS], flush=True)
        value = account(rows, data["series"][f"{SEEDS[0]}-{p}"])
        print(
            p,
            "additional ms per saved start",
            value["median_extra_ns_per_saved_run"] / 1e6,
            flush=True,
        )
        groups[p] = value
    out = dict(
        python=python_version(),
        system=sys.platform,
        profiles=groups,
        plan=PLAN,
        source=digest(data),
    )
    validate(out, data)
    return out


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    args = cli.parse_args()
    record = run()
    if args.record:
        from ..common import save

        save(COST, record)
