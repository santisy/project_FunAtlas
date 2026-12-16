"""Compare two fresh Flash calls per calibration example with the archived decision."""

import argparse
import json
import os
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations
from pathlib import Path

from funatlas.flash import Flash, request_digest
from funatlas.studio.cohorts import assemble
from funatlas.studio.depth import current_pack
from funatlas.studio.design_model import DesignModel
from funatlas.studio.fieldwork import Observation
from funatlas.studio.pack import rows

from . import scrutiny
from .admit_build import recover
from .allocation import receipt_totals
from .audit import PUBLIC, require
from .capture import write
from .precision_sample import PLAN_FILE, file_hash
from .precision_study import verify as selected
from .qualified import grades
from .replay import read

METHOD = "deliberation"
NAMES = ("original", "repeat_1", "repeat_2")
PLAN = PLAN_FILE.with_name("repeatability-plan.md")
PLAN_SHA = "abb175e1d5e8749d14f685f2736822b29a8d8785ea8bfbc04cbe47fcf83ed2d5"
ORIGINAL = "761dda7e8b02e541737dea908ba3b14805a6a2bbc4483e7f77add4f30a3b77c3"
RESULT = PUBLIC / "repeatability.json"


def baseline():
    study = PUBLIC / "precision-study.json"
    require(file_hash(PLAN) == PLAN_SHA and file_hash(study) == ORIGINAL, "Changed registration")
    require(selected()[0]["methods"] == [METHOD], "Changed selected screen")
    return read(study)["runs"][METHOD]


def compare(truth: dict, rounds: dict[str, dict[str, str]]):
    keys = set(truth)
    require(
        list(rounds) == list(NAMES)
        and all(list(values) == list(truth) for values in rounds.values()),
        "Missing or misordered ratings",
    )
    approved = {k for k in keys if truth[k] == "pass"}
    valid = {
        k for k in keys if all(run[k] not in {"invalid", "incomplete"} for run in rounds.values())
    }
    yes = {name: {k for k in keys if run[k] == "pass"} for name, run in rounds.items()}
    votes = {k: sum(k in positive for positive in yes.values()) for k in keys}
    disputed = {k for k in keys if votes[k] in {1, 2}}
    flips = {
        a + "_to_" + b: {"withheld": len(yes[a] - yes[b]), "newly_accepted": len(yes[b] - yes[a])}
        for a, b in combinations(NAMES, 2)
    }
    yes["majority"] = {k for k, v in votes.items() if v >= 2}
    yes["unanimous"] = {k for k, v in votes.items() if v == 3}
    return {
        "count": len(keys),
        "approved": len(approved),
        "accepted_times": [sum(n == i for n in votes.values()) for i in range(4)],
        "unstable": len(disputed),
        "all_valid": len(valid),
        "unstable_all_valid": len(disputed & valid),
        "flips": flips,
        "verdicts": {name: dict(Counter(run.values())) for name, run in rounds.items()},
        "policies": {
            name: {
                "kept": len(keep),
                "usable": len(keep & approved),
                "errors": len(keep - approved),
                "lost": len(approved - keep),
                "precision": round(len(keep & approved) / len(keep), 6) if keep else None,
            }
            for name, keep in yes.items()
        },
    }


def scores(first, repeats, truth):
    require(list(repeats) == list(NAMES[1:]), "Missing repeat")
    stamps, bills, rounds = {}, {}, {}
    for name, records in {NAMES[0]: first, **repeats}.items():
        calls = {}
        verdicts = {}
        for ref, row in zip(first, records, strict=True):
            require(row["key"] == ref["key"] and row["method"] == METHOD, "Different study item")
            (call,) = scrutiny.validate(row)
            key = call.input_sha256
            require(key == ref["calls"][0]["input_sha256"] and key not in calls, "Different input")
            require(key not in stamps or stamps[key] < call.requested_at, "Reused earlier receipt")
            stamps[key] = call.requested_at
            calls[key] = call
            verdicts[row["key"]] = row["verdict"]
        rounds[name] = verdicts
        bills[name] = receipt_totals(calls, dict.fromkeys(calls, METHOD))
    extra = sum(bills[name]["estimated_cny"] for name in NAMES[1:])
    return {**compare(truth, rounds), "cost": bills, "additional_cny": round(extra, 8)}


def sample(root: Path, first):
    path = root / "precision-calibration/observations.jsonl"
    require(
        file_hash(path) == read(PUBLIC / "precision-calibration.json")["sha256"],
        "Changed private input",
    )
    cohort = PUBLIC.parent / "casual"
    pack = assemble(current_pack(), cohort / "candidates.jsonl", cohort / "catalog.jsonl")
    items = list(
        recover(
            rows(path, Observation),
            root / "steam",
            root / "casual-steam",
            root / "community/inputs.jsonl",
            pack.genres,
            pack.catalog,
        )
    )
    for original, item in zip(first, items, strict=True):
        require(
            original["key"] == item.fragment.key
            and original["calls"][0]["input_sha256"] == request_digest(scrutiny.body(item, METHOD)),
            "Reconstructed input differs from original",
        )
    return items


class RepeatMeter(DesignModel):
    def measure(self, stage, body):
        return super().measure("field04-repetition", body)


def collect(root, first):
    items = sample(root, first)
    folder = root / "repeatability"
    folder.mkdir(exist_ok=True)
    source = file_hash(Path(__file__))
    lock = folder / "registration.json"
    if not lock.exists():
        write(lock, {"protocol": PLAN_SHA, "script": source})
    require(read(lock) == {"protocol": PLAN_SHA, "script": source}, "Changed experiment")
    repeats = {}
    with Flash() as client, ThreadPoolExecutor(max_workers=6) as pool:
        meter = RepeatMeter(client)
        for name in NAMES[1:]:
            base = folder / name
            (base / "receipts").mkdir(parents=True, exist_ok=True)

            def check(item, destination=base):
                return scrutiny.inspect_one(item, METHOD, destination, meter)

            repeats[name] = list(pool.map(check, items))
            print(name, len(repeats[name]), "responses", flush=True)
    return repeats


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--live", type=Path, help="Private capture folder. Send 240 additional requests"
    )
    cli.add_argument(
        "--check-inputs", type=Path, help="Rebuild all request digests without sending them"
    )
    args = cli.parse_args()
    first = baseline()
    truth = grades(PUBLIC, "calibration")
    if args.check_inputs:
        print(len(sample(args.check_inputs, first)), "matching requests")
        return
    if args.live:
        os.umask(0o077)
        require(not RESULT.exists(), "Study already saved")
        repeats = collect(args.live, first)
    else:
        repeats = read(RESULT)["repeats"]
    report = {
        "plan_sha256": PLAN_SHA,
        "original_sha256": ORIGINAL,
        "code_sha256": file_hash(Path(__file__)),
        "repeats": repeats,
        "statistics": scores(first, repeats, truth),
    }
    if args.live:
        with RESULT.open("x") as f:
            print(json.dumps(report, separators=(",", ":")), file=f)
    require(read(RESULT) == report, "Changed repeatability results")
    print(json.dumps({k: v for k, v in report["statistics"].items() if k != "cost"}))


if __name__ == "__main__":
    main()
