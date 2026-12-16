"""Validate source selection studies and all public MCP turns without a provider or SQL."""

import argparse
import json
from collections import Counter
from hashlib import sha256

from funatlas.flash import Completion
from funatlas.studio.engine import Request
from funatlas.studio.fieldwork import expanded_pack

from . import reference_check, reference_recovery, v4_incidents
from .field.audit import lines, require, tsv
from .host import digest
from .reference_check import DEST


def writer_charges(samples):
    """Price every verified Tape response, including a truncated final attempt."""
    for item in samples:
        tokens = item["call"]["usage"]
        yield dict(
            prompt_tokens=tokens["prompt_tokens"],
            cache_hits=tokens["prompt_cache_hit_tokens"],
            completion_tokens=tokens["completion_tokens"],
        )


def judgments(panels, file):
    columns = ("overclaim", "addresses_gap", "narrow_supported")
    marks = list(tsv(file))
    for panel, item in zip(panels, marks, strict=True):
        require(
            list(item) == ["id", *columns, "reason"]
            and panel["id"] == item["id"]
            and all(item[key] in ("0", "1") for key in columns)
            and 16 <= len(item["reason"]) <= 300
            and item["reason"].isprintable(),
            "Invalid source assessment",
        )
    return dict(
        inputs=digest(panels),
        judgments=sha256(file.read_bytes()).hexdigest(),
        count=len(marks),
        **{k: sum(int(m[k]) for m in marks) for k in columns},
        concerns=[m["id"] for m in marks if [m[k] for k in columns] != ["0", "1", "1"]],
    )


def source_check(pack, same_game):
    name = "roles" if same_game else "followup"
    file = "role-judgments.tsv" if same_game else "judgments.tsv"
    rows = list(lines(DEST / (name + ".jsonl")))
    report = reference_recovery.score(pack, rows, same_game=same_game)
    panels = reference_recovery.assessment(rows, versions=same_game)
    report["review"] = judgments(panels, DEST / file)
    report["searches"] = dict(Counter(s["check"] or "none" for s in report["results"]))
    report["answered"] = {
        subset: dict(Counter(r["status"] for r in report["results"] if r["id"].startswith(k)))
        for subset, k in (("targets", "r"), ("limits", "n"))
    }
    return report


def incident(pack, name, policy):
    rows = list(lines(DEST / (name + ".jsonl")))
    report = v4_incidents.audit(pack, rows, source_policy=policy)
    report["transcript"] = digest(rows)
    report["new_references"] = [
        row["label"]
        for row in rows
        if (row.get("response", {}).get("source_review") or {}).get("outcome") == "new_citation"
    ]
    return report


def diagnostic(pack):
    """A single separate planner diagnostic cannot recover missing provider output."""
    rows = list(lines(DEST / "diagnostic.jsonl"))
    require(len(rows) == 1, "Unexpected planner diagnostic")
    request = Request(**v4_incidents.cases()[0]["q08"][0])
    plan = reference_check.ask(pack, request, "original", rows)
    call = Completion.model_validate(rows[0])
    return dict(
        digest=digest(rows),
        valid=plan is not None,
        input_sha256=call.input_sha256,
        tokens=call.usage.model_dump(),
    )


def evaluate(pack):
    comparison = reference_check.verify(pack)
    return dict(
        dataset=pack.revision,
        planner=comparison["runs"],
        diagnostic=diagnostic(pack),
        incidents={
            name: incident(pack, name, policy)
            for name, policy in (
                ("initial", False),
                ("factual", True),
                ("release", True),
                ("rolecheck", "same_game"),
            )
        },
        first=source_check(pack, False),
        same_game=source_check(pack, True),
    )


def verify(pack):
    result = evaluate(pack)
    expected = json.loads((DEST / "quality.json").read_bytes())
    require(result == expected, "Changed consultation results")
    # Keep the historical comparisons immutable. The later run restores the maker's brief.
    serving = incident(pack, "serving", "serving")
    require(
        serving["transcript"] == "7999954ce758041e3ba8b0f336e15ea468cfaf7a019d93c8db5617a9d1706c60"
        and serving["turns"] == 14
        and serving["usage"]["requests"] == 35
        and all(p["status"] != "failed" for p in serving["probes"]),
        "Changed session-aware service check",
    )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Create a new public score file")
    args = parser.parse_args()
    pack = expanded_pack()
    if args.write:
        result = evaluate(pack)
        reference_check.write(DEST / "quality.json", result)
    else:
        result = verify(pack)
    print(result["dataset"])
    for which in ("first", "same_game"):
        print(which, result[which]["totals"], result[which]["review"]["concerns"])


if __name__ == "__main__":
    main()
