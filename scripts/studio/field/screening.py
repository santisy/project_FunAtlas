"""Derive the maker-facing review index from the same decisions used by the data audit."""

from collections import defaultdict
from pathlib import Path

from funatlas.studio.records import Screening

from .audit import PUBLIC, lines, require, tsv
from .lineage import SHEETS
from .refine import ELIGIBLE, PUBLISH


def derive(ledger: Path, reviews: Path = PUBLIC) -> dict[str, Screening]:
    released = {}
    for row in tsv(ledger / "decisions.tsv"):
        if row["outcome"] == "published":
            key = row["key"]
            require(key not in released, "Duplicate published key")
            released[key] = row["stage"], row["sample"]
    checks = {}
    for item in lines(ledger / "refinement.jsonl"):
        key = item["key"]
        if key in released:
            tags, fields = item["index"]["status"], item["fields"]["status"]
            require(
                key not in checks and tags in ELIGIBLE and fields in PUBLISH,
                "Unconfirmed fields in the screening index",
            )
            checks[key] = tags == "stance", fields == "no-appraisal"
    require(checks.keys() == released.keys(), "Missing field checks")
    sheets = defaultdict(list)
    for name in SHEETS:
        for verdict in tsv(reviews / (name + ".tsv")):
            key = verdict["key"]
            if key in released:
                status = verdict.get("decision", verdict.get("original", "hold"))
                require(status == "pass" and name not in sheets[key], "Held or repeated assessment")
                sheets[key].append(name)
    result = {}
    for item in lines(ledger / "precision.jsonl"):
        key = item["key"]
        if key not in released:
            continue
        require(key not in result and item["checks"], "Missing or repeated final check")
        for check in item["checks"]:
            require(
                check["key"] == key
                and check["verdict"] == "pass"
                and check["calls"]
                and check["calls"][-1]["finish"] == "stop",
                "Incomplete final check",
            )
        stage, sample = released[key]
        disputed, unsupported = checks[key]
        result[key] = Screening(
            stage=stage,
            sample=sample,
            appraisal_disputed=disputed,
            appraisal_unsupported=unsupported,
            final_request_sha256=item["checks"][-1]["calls"][-1]["input_sha256"],
            assistant_checks=tuple(sheets[key]),
        )
    require(result.keys() == released.keys(), "Missing final check")
    return dict(sorted(result.items()))
