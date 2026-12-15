"""Offline checks for the published design conversations and source identities."""

import argparse
import json
from pathlib import Path
from statistics import median

from funatlas.flash import MODEL
from funatlas.studio.billing import FINGERPRINT
from funatlas.studio.discovery import cite
from funatlas.studio.engine import Advice
from funatlas.studio.pack import load

from .design_eval import CASES, GROUNDING
from .host import verify

TARGETS = {
    "refund-1": "chrono-patch05-b",
    "refund-2": "tavern-patch01-b",
    "cost-1": "wildfrost-patch01-d",
    "cost-2": "wildfrost-patch01-d",
    "pace-1": "gordian-patch01-c",
    "review-1": "train-en02-2",
}


def audit(folder):
    pack = load()
    times = []
    outcomes = {}
    cited = 0
    for name, turns in {**CASES, **GROUNDING}.items():
        for i, task in enumerate(turns, 1):
            key = f"{name}-{i}"
            row = json.loads((folder / (key + ".json")).read_bytes())
            verify(row["request"] == {**task, "new_project": i == 1}, "Task mismatch")
            d = Advice.model_validate(row["response"])
            verify(d.turn == i and (i == 1 or bool(d.revision)), "Missing follow-up")
            verify(
                all(r.model == MODEL and r.fingerprint == FINGERPRINT for r in d.receipts),
                "Deployment mismatch",
            )
            for ref, source in zip(d.references, d.sources, strict=True):
                verify(source == cite(pack, ref.key), "Source drift")
                verify(
                    ref.key in d.retrieved and ref.excerpt in source.statement, "Invalid excerpt"
                )
                cited += 1
            rank = None
            if key in TARGETS and TARGETS[key] in d.retrieved:
                rank = d.retrieved.index(TARGETS[key]) + 1
            if key == "opening-2":
                verify(
                    d.calculation
                    and d.calculation.payable_hands == "146"
                    and d.calculation.equally_likely_hands == "252",
                    "Draw mismatch",
                )
            outcomes[key] = {
                "status": d.status,
                "sources": [s.key for s in d.sources],
                "target": TARGETS.get(key),
                "target_position": rank,
                "stage_count": len(d.receipts),
                "self_edit": bool(d.source_correction),
            }
            times.append(sum(r.ms for r in d.receipts))
    return {
        "turns": len(times),
        "excerpts": cited,
        "retrieved_targets": sum(bool(v["target_position"]) for v in outcomes.values()),
        "cited_targets": sum(v["target"] in v["sources"] for v in outcomes.values()),
        "median_model_ms": round(median(times)),
        "max_model_ms": round(max(times)),
        "records": outcomes,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    print(json.dumps(audit(parser.parse_args().folder), indent=2))
