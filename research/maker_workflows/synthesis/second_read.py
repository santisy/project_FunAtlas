"""Fidelity pilot. Re-check each distinct citation in isolation using the existing support contract."""

import argparse
from collections import Counter

from funatlas.studio.snapshot import load

from . import evidence_check as ec
from .cohort import ROOT, development, immutable, read
from .meter import SCALE, obtain


def run(*, live=False):
    tasks = development()
    answers = read(ROOT / "pilot/answers.json")
    p = load().pack
    pairs = {(q, r["keys"][0]) for rows in answers.values() for q, r in rows.items() if r["keys"]}
    requests = {
        (q, k): ec.request(tasks[q]["question"], p.notes[k].statement) for q, k in sorted(pairs)
    }
    receipts = obtain("check", requests, live=live, ceiling=SCALE)
    checks = {}
    for (q, k), receipt in receipts.items():
        result = (
            ec.assess(tasks[q]["question"], p.notes[k].statement, receipt.content)
            if receipt.finish == "stop"
            else None
        )
        checks.setdefault(q, {})[k] = result.model_dump() if result else None
    immutable(ROOT / "pilot/checks.json", checks)
    print(Counter(r["fit"] if r else None for rows in checks.values() for r in rows.values()))


def score():
    answers = read(ROOT / "pilot/answers.json")
    checks = read(ROOT / "pilot/checks.json")
    results = read(ROOT / "pilot/broader.json")
    counts = {}
    for arm, rows in answers.items():
        table = Counter()
        for q, r in rows.items():
            if not r["keys"]:
                continue
            k = r["keys"][0]
            c = checks[q][k]
            direct = k in results[arm][q]["direct"]
            useful = k in results[arm][q]["useful"]
            primary = r["draft"]["missing"] is None
            agree = c and c["fit"] == "complete"
            for flag, value in (
                ("all", True),
                ("write", primary),
                ("check", agree),
                ("both", primary and agree),
            ):
                if value:
                    table[flag + ("_direct" if direct else "_partial" if useful else "_other")] += 1
        print(arm, dict(table))
        counts[arm] = table
    immutable(ROOT / "pilot/check-metrics.json", counts)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--score", action="store_true")
    args = ap.parse_args()
    if args.score:
        score()
    else:
        run(live=args.live)
