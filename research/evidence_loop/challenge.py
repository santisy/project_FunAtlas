"""A prospective model check on the already rated panel, blinded to all ratings and strata."""

import argparse
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from itertools import batched
from pathlib import Path

from funatlas.flash import Flash
from scripts.studio.field.account_check import check

from .meter import StudyMeter, Tape, exclusive, read

BASE = Path(".cache/v05/label-recovery")
PANEL = "10bdff23922976f7fefd78ea20abece21826a2601ee5271399dbc123c593690e"


def run(live):
    raw = (BASE / "panel.jsonl").read_bytes()
    if sha256(raw).hexdigest() != PANEL:
        raise ValueError("Wrong panel")
    items = [json.loads(row) for row in raw.splitlines()]

    def process(batch):
        tap = Tape(BASE / "challenge" / batch[0]["id"], "audit", live)
        try:
            flags = check(tap, [(r["passage"], r["statement"]) for r in batch])
        except RuntimeError as err:
            if str(err) not in {
                "Flash returned an invalid answer. No turn was saved.",
                "Incomplete study reply",
            }:
                raise
            flags = ["invalid"] * len(batch)
        tap.complete()
        return [
            {"id": item["id"], "result": flag, "check": tap.calls[-1]["reply"]["input_sha256"]}
            for item, flag in zip(batch, flags, strict=True)
        ]

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = [row for group in pool.map(process, batched(items, 5)) for row in group]
    path = Path(__file__).with_name("challenge.json")
    if live and not path.exists():
        exclusive(path, results)
    if results != read(path):
        raise ValueError("Review prediction drift")
    print(len(results), Counter(r["result"] for r in results))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    run(StudyMeter(Flash()) if parser.parse_args().live else None)
