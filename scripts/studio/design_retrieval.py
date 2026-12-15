"""Compare fixed retrieval paths. Cached Flash rewrites can be rescored offline."""

import argparse
import csv
import json
import time
from collections import defaultdict
from contextlib import ExitStack
from hashlib import sha256
from pathlib import Path

from funatlas.config import Settings
from funatlas.flash import Flash
from funatlas.studio.design_model import DesignModel
from funatlas.studio.design_search import Search, contextual_sources, sources
from funatlas.studio.engine import PLAN, Plan, generate
from funatlas.studio.retrieval import rank
from funatlas.studio.service import open_library

BASE = Path("eval/v02")


def measure(lib, model, cache):
    rows = []
    for track in ("evidence", "dialogue"):
        path = BASE / (track + ".tsv")
        revision = sha256(path.read_bytes()).hexdigest()
        if track == "evidence" and revision != path.with_suffix(".sha256").read_text().split()[0]:
            raise ValueError("The original question set has changed")
        with path.open() as f:
            for row in csv.DictReader(f, delimiter="\t"):
                key, query, prior = row["key"], row["query"], row.get("history", "")
                if key not in lib.pack.apps:
                    raise ValueError("Missing target")
                path_cache = cache / (track + "-" + row["id"] + ".json")
                if not path_cache.exists():
                    if not model:
                        raise RuntimeError("Missing rewrite. Use --live to regenerate.")
                    receipts = []
                    plan = generate(
                        model,
                        receipts,
                        "understand",
                        PLAN,
                        {
                            "turn": 2 if prior else 1,
                            "ask": query,
                            "game": "",
                            "playtest": "",
                            "memory": prior,
                            "recent": [],
                        },
                        Plan,
                        600,
                    )
                    record = {
                        "source": revision,
                        "planner": sha256(PLAN.encode()).hexdigest(),
                        "searches": plan.searches,
                        "receipts": [r.model_dump(mode="json") for r in receipts],
                    }
                    path_cache.write_text(json.dumps(record, indent=2) + "\n")
                record = json.loads(path_cache.read_bytes())
                if (
                    record["source"] != revision
                    or record["planner"] != sha256(PLAN.encode()).hexdigest()
                ):
                    raise ValueError("Cached rewrite does not match this protocol")
                searches = record["searches"]
                ranked = {}
                for mode in ["lexical", "vector"]:
                    with lib.read() as conn:
                        ranked[mode] = getattr(
                            rank(conn, lib, query, mode=mode, study=False), mode
                        )[:10]
                for mode, phrases in {
                    "hybrid": [query],
                    "concat": [(prior + " " + query).strip()],
                    "rewrite": searches,
                    "combined": [query, *searches],
                    "context_plus_rewrite": [(prior + " " + query).strip(), *searches],
                }.items():
                    ranked[mode] = [
                        r.key
                        for r in sources(lib, Search(query=phrases[0], limit=10), extra=phrases[1:])
                    ]
                _, results = contextual_sources(lib, query, prior, searches)
                ranked["studio"] = [r.key for r in results]
                rows.append(
                    dict(
                        track=track,
                        id=row["id"],
                        target=key,
                        top=ranked,
                        latency_ms=round(sum(r["ms"] for r in record["receipts"])),
                    )
                )
    return rows


def summarize(rows):
    out = {}
    for track in ["evidence", "dialogue"]:
        values = defaultdict(list)
        for row in rows:
            if row["track"] != track:
                continue
            for mode, keys in row["top"].items():
                values[mode].append(keys.index(row["target"]) + 1 if row["target"] in keys else 11)
        out[track] = {
            mode: {
                "n": len(k),
                "hit1": k.count(1),
                "hit5": sum(x <= 5 for x in k),
                "hit10": sum(x <= 10 for x in k),
                "mrr10": round(sum(1 / x for x in k if x <= 10) / len(k), 4),
            }
            for mode, k in values.items()
        }
    return out


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--cache", type=Path, required=True)
    cli.add_argument("--live", action="store_true")
    cli.add_argument("--current", action="store_true", help="Measure the expanded edition")
    args = cli.parse_args()
    args.cache.mkdir(exist_ok=True, parents=True)
    started = time.monotonic()
    with open_library(Settings(), current=args.current) as lib, ExitStack() as stack:
        if not lib.encoder:
            raise RuntimeError("Vector retrieval requires the pinned encoder")
        model = DesignModel(stack.enter_context(Flash())) if args.live else None
        rows = measure(lib, model, args.cache)
        report = {"edition": lib.edition, "summary": summarize(rows), "rows": rows}
        args.out.write_text(json.dumps(report, indent=2) + "\n")
        print(report["summary"], round(time.monotonic() - started, 1))
