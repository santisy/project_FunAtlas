"""One bounded sweep of the existing catalog. Reuse exactly the same ledger and version checks."""

import argparse
import json
from collections import Counter
from pathlib import Path

from funatlas.studio.catalog import listings

from .extract import execute, hydrate
from .sampling import locate, priority, receipt

SAMPLE = Path("eval/v02/sampling.json")
MORE = SAMPLE.with_name("expansion.json")


def expand():
    rows = listings()
    snapshot = json.loads(SAMPLE.read_bytes())
    exclude = set(snapshot["apps"])
    games = sorted(
        (g for g in rows.values() if g.status == "released" and g.app not in exclude),
        key=priority,
    )
    return locate(rows, games, max_units=1, versions={u["source"] for u in snapshot["units"]})


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--live", required=True, action="store_true")
    p.add_argument("--billable", action="store_true")
    p.add_argument("--ledger", type=Path)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    if a.out.exists():
        data = hydrate(json.loads(a.out.read_bytes()))
    else:
        data = expand()
        with a.out.open("x", encoding="utf-8") as stream:
            print(json.dumps(receipt(data), ensure_ascii=False, indent=1), file=stream)
    print(len(data["apps"]), len(data["units"]), Counter(data["skipped"].values()), flush=True)
    if a.billable:
        if not a.ledger or not (a.ledger / "extract.jsonl").is_file():
            p.error("Use the original ledger from the first pass")
        execute(data, a.ledger, 160, prefix="more-")
