"""Compare precision screens against disjoint assistant judgments, then freeze a policy."""

import argparse
import json
import os
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from itertools import combinations
from pathlib import Path

from funatlas.flash import Flash
from funatlas.studio.cohorts import assemble
from funatlas.studio.depth import current_pack
from funatlas.studio.design_model import DesignModel
from funatlas.studio.fieldwork import Observation
from funatlas.studio.pack import rows

from .admit_build import recover
from .audit import PUBLIC, require, tsv
from .precision_sample import PLAN, PLAN_FILE, file_hash
from .replay import read
from .scrutiny import METHODS, inspect_one, validate


def check_code(plan):
    require(
        file_hash(PLAN_FILE) == plan["plan_sha256"] == PLAN
        and plan["trial"] == "calibration"
        and plan["selected"] == len(plan["items"]) > 0
        and set(plan["code"]) == {"precision_sample", "precision_study", "scrutiny"}
        and all(
            file_hash(Path(__file__).with_name(p + ".py")) == v for p, v in plan["code"].items()
        ),
        "Changed precision plan or code",
    )


def score(plan, truth, screenings):
    keys = [item["key"] for item in plan["items"]]
    require(
        len(set(keys)) == len(keys) == len(truth) and {r["key"] for r in truth} == set(keys),
        "Calibration sample changed",
    )
    good = {r["key"] for r in truth if r["decision"] == "pass"}
    useful = {r["key"] for r in truth if r["statement"] == "ok" and r["useful"] == "ok"}
    require(
        good and good <= useful and all(r["decision"] in ("pass", "hold") for r in truth),
        "Missing or inconsistent reference labels",
    )
    require(set(screenings) == set(METHODS), "Missing screen")
    passed = {}
    cost = {}
    for method, runs in screenings.items():
        require(
            [r["key"] for r in runs] == keys and all(r["method"] == method for r in runs),
            "Changed method or order",
        )
        passed[method] = {r["key"] for r in runs if r["verdict"] == "pass"}
        charges = {receipt.input_sha256: receipt for run in runs for receipt in validate(run)}
        cost[method] = sum(r.usage.cost_cny(peak=False) for r in charges.values())
    scores = []
    for count in range(len(METHODS) + 1):
        for policy in combinations(sorted(METHODS), count):
            retained = set(keys).intersection(*(passed[m] for m in policy))
            by_genre = Counter(r["genre"] for r in plan["items"] if r["key"] in retained)
            true = len(retained & good)
            per_1000 = sum(cost[m] for m in policy) * 1000 / len(keys)
            scores.append(
                dict(
                    methods=list(policy),
                    candidates=len(keys),
                    approved=len(good),
                    retained=len(retained),
                    by_genre=dict(by_genre),
                    passed=true,
                    lost=len(good) - true,
                    unfit=len(retained - useful),
                    other_defects=len((retained & useful) - good),
                    precision=round(true / len(retained), 6) if retained else None,
                    recall=round(true / len(good), 6),
                    f_half=round(5 * true / (len(good) + 4 * len(retained)), 8),
                    off_peak_cny_per_thousand=round(per_1000, 6),
                    eligible=(
                        true * 10 >= 3 * len(good)
                        and len(by_genre) == 6
                        and min(by_genre.values()) >= 3
                        and per_1000 <= 6
                    ),
                )
            )
    return sorted(
        scores,
        key=lambda s: (
            not s["eligible"],
            -s["f_half"],
            s["unfit"],
            s["off_peak_cny_per_thousand"],
            s["methods"],
        ),
    )


def verify(root=PUBLIC):
    plan = read(root / "precision-calibration.json")
    check_code(plan)
    result = read(root / "precision-study.json")
    ratings = root / "precision-calibration.tsv"
    require(
        result["plan_sha256"] == file_hash(root / "precision-calibration.json")
        and result["grades_sha256"] == file_hash(ratings),
        "Changed precision evidence",
    )
    ranked = score(plan, list(tsv(ratings)), result["runs"])
    require(
        result["scores"] == ranked and ranked[0]["eligible"],
        "Changed decision or no eligible option",
    )
    return ranked


def collect(root, live):
    plan = read(PUBLIC / "precision-calibration.json")
    check_code(plan)
    path = root / "precision-calibration/observations.jsonl"
    require(file_hash(path) == plan["sha256"], "Changed frozen sample")
    folder = PUBLIC.parent / "casual"
    pack = assemble(current_pack(), folder / "candidates.jsonl", folder / "catalog.jsonl")
    sample = list(
        recover(
            rows(path, Observation),
            root / "steam",
            root / "casual-steam",
            root / "community/inputs.jsonl",
            pack.genres,
            pack.catalog,
        )
    )
    require(
        [c.fragment.key for c in sample] == [r["key"] for r in plan["items"]],
        "Wrong private sample",
    )
    with ExitStack() as context:
        meter = DesignModel(context.enter_context(Flash())) if live else None
        pool = context.enter_context(ThreadPoolExecutor(max_workers=12))
        runs = {
            method: list(
                pool.map(lambda c, m=method: inspect_one(c, m, root / "production", meter), sample)
            )
            for method in METHODS
        }
    return runs


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--private", type=Path)
    p.add_argument("--live", action="store_true")
    p.add_argument(
        "--score",
        action="store_true",
        help="Publish the calibration summary after reference grades are sealed",
    )
    args = p.parse_args()
    os.umask(0o077)
    if args.private:
        runs = collect(args.private, args.live)
        if not args.score:
            print("Receipts recorded. No reference decisions accessed.")
            raise SystemExit
        plan_path = PUBLIC / "precision-calibration.json"
        grades = PUBLIC / "precision-calibration.tsv"
        result = dict(
            plan_sha256=file_hash(plan_path),
            grades_sha256=file_hash(grades),
            runs=runs,
            scores=score(read(plan_path), list(tsv(grades)), runs),
        )
        with (PUBLIC / "precision-study.json").open("x") as target:
            print(json.dumps(result, separators=(",", ":")), file=target)
    for row in verify():
        print(row)
