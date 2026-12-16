"""Trace one new Steam or discussion candidate through the public ledgers, offline."""

import argparse
import csv
import hashlib
import json
import re
from pathlib import Path

SHEETS = (
    "holds",
    "steam-spot",
    "confirmation",
    "diagnosis",
    "validation",
    "admission-validation",
    "casual-validation",
    "precision-calibration",
    "precision-test",
    "discussion-review",
)


def read_checked(path: Path, expected: str):
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
            raise ValueError(f"File changed since audit: {path.name}")
    return path


def matching(path, *terms):
    """Use a byte prefilter for large ledgers. Check the parsed field before using a row."""
    needles = tuple(t.encode() for t in terms if t)
    with path.open("rb") as stream:
        for line in stream:
            if any(n in line for n in needles):
                yield json.loads(line)


def table(path):
    with path.open(encoding="utf-8", newline="") as stream:
        yield from csv.DictReader(stream, delimiter="\t")


def one(rows, *, required=False):
    result = list(rows)
    if len(result) > 1 or (required and not result):
        raise ValueError("Expected one unambiguous entry for this candidate")
    return result[0] if result else None


def trace(ledger: Path, field: Path, key: str):
    if not re.fullmatch(r"[a-z0-9-]{1,128}", key):
        raise ValueError("Use one candidate key from decisions.tsv")
    audit = json.loads((ledger / "audit.json").read_bytes())
    manifest = read_checked(field / "manifest.json", audit["revision"])
    evidence = read_checked(
        field / "observations.jsonl", json.loads(manifest.read_bytes())["observations_sha256"]
    )

    def checked(name):
        return read_checked(ledger / name, audit["files"][name])

    decision = one(r for r in table(checked("decisions.tsv")) if r["key"] == key)
    if not decision:
        raise ValueError("No such new Steam or discussion candidate in decisions.tsv")
    batch = decision["batch"]
    app = int(decision["app"])
    plan = one(
        (
            r
            for r in matching(checked("sampling.jsonl"), batch)
            if batch in r["batches"] and r["app"] == app and r["stage"] == decision["stage"]
        ),
        required=True,
    )
    record = one(r for r in matching(evidence, key) if r["note"]["key"] == key)
    if (decision["outcome"] == "published") != bool(record) or (record and record["app"] != app):
        raise ValueError("The release and decision disagree")
    steps = {
        name: decision[name] for name in ("assessment", "alignment", "entailment") if decision[name]
    }
    pointers = {"alignment": decision["check"], "entailment": decision["verifier"]}
    parents = {}
    prior = one(r for r in table(checked("split-retries.tsv")) if r["key"] == key)
    if prior:
        if (
            not prior["initial"]
            or not prior["terminal"]
            or prior["terminal"] != decision["verifier"]
        ):
            raise ValueError("Split lineage disagrees with the final check")
        parents = {f"split-{k}": prior[k] for k in ("initial", "intermediate") if prior[k]}
    refined = one(r for r in matching(checked("refinement.jsonl"), key) if r["key"] == key)
    if refined:
        for section, label in (("index", "independent"), ("fields", "anchors")):
            if section in refined:
                steps[label] = refined[section]["status"]
                pointers[label] = refined[label]

    calls = {}

    def remember(step, call):
        fields = (
            "input_sha256",
            "response_sha256",
            "requested_at",
            "model",
            "fingerprint",
            "finish",
            "usage",
        )
        item = {k: call[k] for k in fields}
        if calls.setdefault(step, item) != item:
            raise ValueError(f"Ambiguous {step} receipt")

    for row in matching(checked("receipts.jsonl"), batch, *pointers.values(), *parents.values()):
        if row.get("batch") == batch:
            for index, call in enumerate(row["calls"], start=1):
                remember(f"batch-{index}", call)
        for step, pointer in pointers.items():
            if pointer and step in row and row[step]["input_sha256"] == pointer:
                remember(step, row[step])
        for label, digest in parents.items():
            if row.get("entailment", {}).get("input_sha256") == digest:
                remember(label, row["entailment"])
    if "batch-1" not in calls or any(v and k not in calls for k, v in (pointers | parents).items()):
        raise ValueError("Missing upstream receipt")
    for row in matching(checked("admission.jsonl"), key):
        for candidate, verdict in row["judgments"]:
            if candidate == key:
                label = "admission-" + row["mode"]
                steps[label] = verdict
                remember(label, row)
    row = one(r for r in matching(checked("precision.jsonl"), key) if r["key"] == key)
    for check in row["checks"] if row else ():
        if check["key"] != key:
            raise ValueError("Mismatched final review")
        label = "precision-" + check["method"]
        steps[label] = check["verdict"]
        for index, call in enumerate(check["calls"], start=1):
            remember(f"{label}-{index}", call)
    if record and (not row or not row["checks"] or row["checks"][-1]["verdict"] != "pass"):
        raise ValueError("Missing final approval")
    reviews = []
    for name in SHEETS:
        for row in table(checked(name + ".tsv")):
            if row.get("key") == key:
                decision_code = row.get("decision", row.get("original", "hold"))
                reviews.append(dict(sheet=name, decision=decision_code, reason=row["reason"]))
    return {
        "dataset": audit["revision"],
        "key": key,
        "outcome": decision["outcome"],
        "app": app,
        "sample": decision["sample"],
        "stage": decision["stage"],
        "candidates_in_plan": plan["candidates"],
        "batch": batch,
        "record": record,
        "checks": steps,
        "assessments": reviews,
        "receipts": calls,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("key", help="An evidence key or a rejected candidate in decisions.tsv")
    parser.add_argument(
        "--json", action="store_true", help="Include source metadata and receipt hashes"
    )
    args = parser.parse_args()
    here = Path(__file__).resolve().parent
    if here.name == "audit":
        ledger, field = here, here.parent / "field"
    else:
        root = here.parents[2]
        ledger, field = root / "eval/v04/field", root / "src/funatlas/data/field"
    try:
        result = trace(ledger, field, args.key)
    except (ValueError, OSError, KeyError) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(result, indent=2))
        return
    print(f"Steam {result['app']} · {args.key} · {result['outcome']}")
    if record := result["record"]:
        print(record["note"]["statement"])
        print(record["note"]["limit"])
    print(
        f"{result['stage']} · {result['sample']} · {result['candidates_in_plan']} candidates in this plan"
    )
    for check, verdict in result["checks"].items():
        print(f"{check:<28} {verdict}")
    for step, receipt in result["receipts"].items():
        if step.startswith("split-"):
            print(f"{step:<28} {receipt['finish']} · retried in smaller groups")
    for row in result["assessments"]:
        print(f"{row['sheet']:<28} {row['decision']} · {row['reason']}")
    print(f"{len(result['receipts'])} linked receipts. A batch can cover several candidates.")


if __name__ == "__main__":
    main()
