"""Apply the preregistered precision winner and enforce independent review exclusions."""

import argparse
import os
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from itertools import batched
from pathlib import Path
from tempfile import TemporaryDirectory

from funatlas.flash import Flash
from funatlas.studio.fieldwork import Observation, expanded_pack
from funatlas.studio.pack import rows

from ..community_validation import check_row, summarize
from .admit_build import export_decisions, recover
from .annotation import compact
from .audit import PUBLIC, lines, require, tsv
from .precision_sample import MASK, PILOT, PLAN, file_hash, quota
from .precision_study import check_code, score, verify
from .provider import FieldModel
from .questions import GROUPS
from .replay import read
from .scrutiny import inspect_one, validate


def qualify(item, methods: list[str], production: Path, meter):
    """For an intersection, the first rejected prerequisite determines the outcome."""
    checks = []
    for method in methods:
        assessment = inspect_one(item, method, production, meter)
        checks.append(assessment)
        if assessment["verdict"] != "pass":
            break
    return {"key": item.fragment.key, "checks": checks}


def verify_ledger(path: Path, methods: list[str]):
    dispositions = {}
    charges = {}
    for row in lines(path):
        key = row["key"]
        checks = row["checks"]
        require(
            key not in dispositions and row.keys() == {"key", "checks"},
            "Duplicate precision judgment",
        )
        result = "pass"
        for name, check in zip(methods, checks, strict=False):
            require(
                result == "pass" and check["method"] == name and check["key"] == key,
                "Wrong order or key for precision checks",
            )
            for c in validate(check):
                previous = charges.setdefault(c.input_sha256, c)
                require(c == previous, "Conflicting precision requests")
            result = check["verdict"]
        require(
            len(checks) <= len(methods) and (result != "pass" or len(checks) == len(methods)),
            "Unfinished precision checks",
        )
        dispositions[key] = result
    return dispositions, charges


def checked_assessment(public: Path, trial: str):
    """Bind every assessment axis and sampling cell to the sealed public roster."""
    plan = read(public / f"precision-{trial}.json")
    require(
        plan["trial"] == trial
        and plan["plan_sha256"] == PLAN
        and plan["pilot_sha256"] == PILOT
        and plan["mask_sha256"] == MASK
        and plan["selected"] == len(plan["items"]) > 0,
        "Changed precision study",
    )
    if trial == "calibration":
        check_code(plan)
    else:
        require(
            plan["code"] == read(public / "precision-calibration.json")["code"],
            "Changed validation code",
        )
    items = list(tsv(public / f"precision-{trial}.tsv"))
    sources = set()
    cells = Counter()
    for ref, item in zip(plan["items"], items, strict=True):
        source = ref["key"].rsplit("-", 1)[0]
        genre, role = ref["genre"], ref["stratum"]
        cells[genre, role] += 1
        require(
            source not in sources
            and genre in GROUPS
            and cells[genre, role] <= ref["target"] == quota(trial, genre).get(role)
            and 1 <= ref["rank"] <= ref["pool"]
            and all(str(value).lower() == item.get(field) for field, value in ref.items()),
            "Mismatched precision assessment or repeated source",
        )
        sources.add(source)
        # The first studies used "patch" for what this plan names "update".
        check_row({**item, "stratum": "patch"} if role == "update" else item)
    return items


def grades(public: Path, trial: str):
    return {r["key"]: r["decision"] for r in checked_assessment(public, trial)}


def assessment_summary(public: Path, trial: str) -> dict:
    """Report pre-exclusion outcomes. Missing fields do not earn credit."""
    items = checked_assessment(public, trial)
    targets = {(g, s): n for g in GROUPS for s, n in quota(trial, g).items()}
    seen = Counter((r["genre"], r["stratum"]) for r in items)
    strata = sorted({s for _, s in targets})
    return {
        "overall": summarize(items),
        "by_genre": {g: summarize([r for r in items if r["genre"] == g]) for g in GROUPS},
        "by_source": {s: summarize([r for r in items if r["stratum"] == s]) for s in strata},
        "unfilled": {f"{g}/{s}": n - seen[g, s] for (g, s), n in targets.items() if seen[g, s] < n},
    }


def calibration_sensitivity(public: Path) -> dict:
    """Remove one title at a time and rerun the fixed scoring rule on the remaining receipts."""
    policy = verify(public)[0]["methods"]
    entries = read(public / "precision-calibration.json")["items"]
    ratings = checked_assessment(public, "calibration")
    runs = read(public / "precision-study.json")["runs"]
    leaders = Counter()
    margins = []
    for app in sorted({r["app"] for r in entries}):
        rest = [r for r in entries if r["app"] != app]
        keep = {r["key"] for r in rest}
        labels = [r for r in ratings if r["key"] in keep]
        checks = {
            m: [r for r in checks_for_method if r["key"] in keep]
            for m, checks_for_method in runs.items()
        }
        ranked = [r for r in score({"items": rest}, labels, checks) if r["eligible"]]
        leaders["+".join(ranked[0]["methods"]) or "original"] += 1
        winner = next(r for r in ranked if r["methods"] == policy)
        alternative = next(r for r in ranked if r["methods"] != policy)
        margins.append(round(winner["f_half"] - alternative["f_half"], 8))
    return {
        "selected_policy": policy,
        "omitted_titles": len(margins),
        "top_rank_counts": dict(leaders),
        "f_half_margin_range": [min(margins), max(margins)],
    }


def decisions(records, calibration, test, discussions=None):
    discussions = discussions or {}
    require(
        calibration.keys() <= records.keys()
        and test.keys() <= records.keys()
        and discussions.keys() <= records.keys()
        and not test.keys() & calibration.keys()
        and not discussions.keys() & (calibration.keys() | test.keys()),
        "Overlapping or missing assessment material",
    )
    require(
        all(records[k] == "pass" for k in test.keys() | discussions.keys()),
        "Test member did not survive the registered checks",
    )
    changes = {}
    for key, code in records.items():
        if code != "pass":
            changes[key] = "precision"
        elif calibration.get(key) == "hold":
            changes[key] = "calibration"
        elif test.get(key) == "hold":
            changes[key] = "validation"
        elif discussions.get(key) == "hold":
            changes[key] = "discussion-review"
    return changes


def execute(args, meter):
    methods = verify()[0]["methods"]
    base = args.input
    pack = expanded_pack(base)
    source = rows(base / "observations.jsonl", Observation)
    inputs = recover(
        source,
        args.private / "steam",
        args.private / "casual-steam",
        args.forum,
        pack.genres,
        pack.catalog,
    )

    def process(item):
        return qualify(item, methods, args.private / "production", meter)

    with TemporaryDirectory(dir=base.parent) as tmp:
        folder = Path(tmp)
        target = folder / "precision.jsonl"
        count = 0
        with ThreadPoolExecutor(max_workers=args.workers) as pool, target.open("w") as ledger:
            for batch in batched(inputs, 500):
                for result in pool.map(process, batch):
                    print(compact(result), file=ledger)
                count += len(batch)
                print(count, "observations", flush=True)
        records, charges = verify_ledger(target, methods)
        require(len(records) == count, "Unaccounted observations")
        print(
            methods,
            dict(Counter(records.values())),
            round(sum(c.usage.cost_cny(peak=False) for c in charges.values()), 4),
            flush=True,
        )
        if not args.output:
            return
        require(
            (base / "admission.jsonl").exists() and not (base / "precision.jsonl").exists(),
            "Apply after admission and before selection for final testing",
        )
        calibration = grades(PUBLIC, "calibration")
        test = grades(PUBLIC, "test") if args.publish else {}
        discussions = {}
        if args.publish:
            from .discussion_audit import review

            discussions, _ = review(PUBLIC, candidate=args.candidate)
        changes = decisions(records, calibration, test, discussions)
        approved = [
            r for r in rows(base / "observations.jsonl", Observation) if r.note.key not in changes
        ]
        require(len(approved) + len(changes) == count, "Unexpected population change")
        print(export_decisions(base, folder, changes, approved), flush=True)
        if args.publish:
            plan = read(PUBLIC / "precision-test.json")
            require(
                plan["inputs"] == [file_hash(args.candidate / "observations.jsonl")],
                "Changed final assessment candidate",
            )
            trial = rows(args.candidate / "observations.jsonl", Observation)
            remaining = [
                r
                for r in trial
                if test.get(r.note.key) != "hold" and discussions.get(r.note.key) != "hold"
            ]
            require(remaining == approved, "Final edition differs beyond the reviewed holds")
        folder.rename(args.output)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--private", type=Path, required=True)
    p.add_argument("--input", type=Path, required=True)
    p.add_argument("--forum", type=Path, required=True)
    p.add_argument("--output", type=Path, help="Omit to warm or check receipts only")
    p.add_argument("--workers", type=int, choices=range(1, 25), default=8)
    p.add_argument("--live", action="store_true")
    p.add_argument("--publish", action="store_true", help="Apply the disjoint validation holds")
    p.add_argument("--candidate", type=Path, help="Frozen version before final validation")
    args = p.parse_args()
    if args.output and args.output.exists():
        p.error("Use a fresh destination.")
    if args.publish and (not args.candidate or not args.output or args.live):
        p.error("Final publication requires --candidate and --output and runs offline.")
    os.umask(0o077)
    with ExitStack() as ctx:
        meter = FieldModel(ctx.enter_context(Flash())) if args.live else None
        execute(args, meter)
