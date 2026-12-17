"""Verify and run the prospectively specified constrained maker comparison."""

import argparse
import asyncio
from collections import Counter
from pathlib import Path

from funatlas.studio import evidence_intent
from funatlas.studio.research_answer import Intent, data

from . import deliverable
from . import transfer_clients as clients
from . import transfer_scores as scoring
from .cohort import HERE, fingerprint, immutable, read, require
from .meter import SCALE, obtain
from .seal import digest, verify
from .transfer_mcp import SOURCES, fetch, inspections
from .transfer_plan import BASE, hashes, tasks

MAIN = "f59da2d5c36e6a12435afc3cd8ce4a41adef89a9ef7817f720ae1c4165fc85f1"


def signatures():
    files = [
        *sorted(HERE.glob("transfer*.py")),
        HERE / "deliverable.py",
        HERE / "panel_probe.py",
        HERE / "transport.py",
        Path("src/funatlas/studio/names.py"),
        Path("src/funatlas/studio/player_panel.py"),
    ]
    require(digest(HERE / "transfer-plan.md") == MAIN, "Changed protocol")
    return dict(
        inherited=fingerprint(verify()),
        code={str(p): digest(p) for p in files},
        protocol=MAIN,
        split=hashes(),
    )


def check(freeze=False):
    locked = signatures()
    path = BASE / "lock.json"
    if freeze:
        immutable(path, locked)
    require(locked == read(path), "Study changed")
    print("Transfer seal", fingerprint(locked), flush=True)


def routing(entries, live=False):
    require(all("criterion" not in v for v in entries.values()), "Unexpected grading data")
    old = {q: evidence_intent.request(t["question"]) for q, t in entries.items()}
    new = {q: deliverable.request(t["question"]) for q, t in entries.items()}
    expected = {
        q: {"personal": "account", "compare": "contrast", "design": "design", "revision": "design"}[
            r["kind"]
        ]
        for q, r in entries.items()
    }
    result = dict(expected=expected)
    for stage, body in (("intent", old), ("output", new)):
        responses = obtain(stage, body, live=live, ceiling=42 * SCALE // 10)
        trial = {}
        for q, r in responses.items():
            try:
                require(r.finish == "stop", "Incomplete")
                trial[q] = (
                    evidence_intent.parse(r.content)
                    if stage == "intent"
                    else Intent.model_validate(data(r.content)).mode
                )
            except ValueError:
                trial[q] = None
        result[stage] = trial
        result[stage + "_receipts"] = {q: r.input_sha256 for q, r in responses.items()}
        print(stage, Counter((expected[q], value) for q, value in trial.items()), flush=True)
    immutable(BASE / "routing.json", result)


def run(stage, live):
    check(freeze=stage == "freeze")
    if stage == "route":
        routing(tasks(), live=live)
    if stage == "issue":
        asyncio.run(fetch(tasks()))
        print("Active contexts", len(clients.assign(tasks(), read(SOURCES))))
    if stage in ("read", "score"):
        assignments = clients.collect(tasks())
        if stage == "read":
            asyncio.run(inspections(tasks(), assignments))
            for name, (_, _, ids) in clients.blind(tasks(review=True), assignments).items():
                print(name.parent.name, name.name, len(ids), fingerprint(ids))
        else:
            require(len(read(BASE / "checked.json")) == 36, "Complete verification first")
            scoring.report(tasks(), scoring.grade(tasks(review=True), assignments))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("stage", choices=("freeze", "route", "issue", "read", "score"))
    ap.add_argument("--live", action="store_true")
    args = ap.parse_args()
    if args.live and args.stage != "route":
        ap.error("Only the routing parity check sends any questions to a provider")
    run(args.stage, args.live)
