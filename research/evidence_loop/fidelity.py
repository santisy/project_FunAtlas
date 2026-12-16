"""Exploratory check after inspecting defects. Never use this as a held-out precision estimate."""

import argparse
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path

from funatlas.flash import Flash
from scripts.studio.field.account_fidelity import assess

from .challenge import BASE, PANEL
from .meter import StudyMeter, Tape, exclusive, read


def run(live):
    raw = (BASE / "panel.jsonl").read_bytes()
    if sha256(raw).hexdigest() != PANEL:
        raise ValueError("Wrong panel")

    def process(row):
        tap = Tape(BASE / "fidelity" / row["id"], "audit", live)
        flags = assess(tap, row["passage"], row["statement"])
        tap.complete()
        return {"id": row["id"], **flags, "check": tap.calls[-1]["reply"]["input_sha256"]}

    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(process, [json.loads(line) for line in raw.splitlines()]))
    path = Path(__file__).with_name("fidelity.json")
    if live and not path.exists():
        exclusive(path, results)
    if results != read(path):
        raise ValueError("Review prediction drift")
    print(len(results), Counter(r["result"] for r in results))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    run(StudyMeter(Flash()) if parser.parse_args().live else None)
