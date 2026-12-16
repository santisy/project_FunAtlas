"""Score a frozen proposal file against the sealed, independent article sample."""

import argparse
import csv
import io
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

from funatlas.studio.fieldwork import Observation
from funatlas.studio.wiki import WikiReference

from .wiki import PRIVATE, PUBLIC, encode, write
from .wiki_validation import (
    SEAL,
    checked_note,
    chosen,
    digest,
    passages,
    registration,
    verify_seal,
)

REPORT = PUBLIC / "validation.json"
VERDICTS = PUBLIC / "validation.tsv"
CHECKS = ("binding", "support", "scope", "inference", "utility")
FIELDS = (
    "key",
    "app",
    "genre",
    "revision",
    "start",
    "end",
    "span_sha256",
    "statement_sha256",
    *CHECKS,
    "decision",
    "reason",
)


def assess(
    refs: dict[int, WikiReference], data: dict[int, str], rules: bytes
) -> list[dict[str, Any]]:
    cases = []
    seen = set()
    for line in rules.splitlines():
        raw = json.loads(line)
        if raw["app"] not in refs:
            continue
        item = Observation.model_validate(raw)
        if item.sample != "wiki" or item.note.key in seen:
            raise ValueError("Repeated proposal or unrelated source in rule artifact")
        seen.add(item.note.key)
        ref = refs[item.app]
        span = item.note.span
        body = data[item.app].encode()
        if not ref.resolves(body):
            raise ValueError("Private source bytes no longer match the registered sample")
        bound = item.source.wiki == ref and span.check(body)
        cases.append(
            {
                "key": item.note.key,
                "app": item.app,
                "genre": ref.genre,
                "revision": ref.revision,
                "start": span.start,
                "end": span.end,
                "span_sha256": span.sha256,
                "statement_sha256": digest(item.note.statement.encode()),
                "binding": "pass" if bound else "hold",
                "statement": item.note.statement,
                "scope_note": item.note.limit,
                "evidence": body[span.start : span.end].decode(errors="replace"),
            }
        )
    return sorted(cases, key=lambda c: (c["genre"], c["app"], c["start"], c["key"]))


def score(
    cases: list[dict[str, Any]], decisions: list[dict[str, str]], data: dict[int, str]
) -> bytes:
    judgments = {row["key"]: row for row in decisions}
    if len(judgments) != len(decisions) or judgments.keys() != {c["key"] for c in cases}:
        raise ValueError("Every sampled proposal needs exactly one decision")
    stream = io.StringIO()
    writer = csv.DictWriter(stream, FIELDS, delimiter="\t", lineterminator="\n")
    writer.writeheader()
    for case in cases:
        row = judgments[case["key"]]
        failed = set() if row["failed"] == "-" else set(row["failed"].split(","))
        if failed - set(CHECKS) or ("binding" in failed) != (case["binding"] == "hold"):
            raise ValueError("Invalid review dimension or disagreement with the byte check")
        verdict = {k: v for k, v in case.items() if k in FIELDS}
        verdict.update({k: "hold" if k in failed else "pass" for k in CHECKS})
        verdict["decision"] = "hold" if failed else "pass"
        verdict["reason"] = checked_note(data[case["app"]], row["reason"])
        writer.writerow(verdict)
    return stream.getvalue().encode()


def summary(
    refs: dict[int, WikiReference], rows: list[dict[str, str]], rule_digest: str, body: bytes
) -> dict[str, Any]:
    if len({r["key"] for r in rows}) != len(rows) or not re.fullmatch("[a-f0-9]{64}", rule_digest):
        raise ValueError("Duplicate rule or invalid artifact digest")
    for row in rows:
        ref = refs[int(row["app"])]
        if (
            ref.genre != row["genre"]
            or ref.revision != int(row["revision"])
            or not 0 <= int(row["start"]) < int(row["end"]) <= ref.nbytes
            or not all(
                re.fullmatch("[a-f0-9]{64}", row[k]) for k in ("span_sha256", "statement_sha256")
            )
            or not row["key"].endswith("-" + row["span_sha256"][:10])
            or not all(row[k] in {"pass", "hold"} for k in CHECKS)
            or row["decision"] != ("hold" if any(row[k] == "hold" for k in CHECKS) else "pass")
            or len(row["reason"]) < 20
        ):
            raise ValueError("Invalid diagnostic, dimension or binding")

    def counts(genre: str | None) -> dict[str, Any]:
        apps = {ref.app for ref in refs.values() if genre is None or ref.genre == genre}
        subset = [row for row in rows if int(row["app"]) in apps]
        covered = {int(row["app"]) for row in subset}
        held = [row for row in subset if row["decision"] == "hold"]
        return {
            "titles": len(apps),
            "with_rules": len(covered),
            "without_rules": sorted(apps - covered),
            "titles_with_holds": len({int(r["app"]) for r in held}),
            "rules": len(subset),
            "held": len(held),
            "passed": len(subset) - len(held),
            "failed_checks": dict(Counter(k for r in held for k in CHECKS if r[k] == "hold")),
        }

    return {
        "source_seal_sha256": digest(SEAL.read_bytes()),
        "rules_sha256": rule_digest,
        "verdicts_sha256": digest(body),
        "overall": counts(None),
        "genres": {k: counts(k) for k in registration()["genres"]},
        "held": [row["key"] for row in rows if row["decision"] == "hold"],
        "role": "Independent assistant check of proposals before editorial decisions. No human labels.",
    }


def verify(rules: bytes | None = None) -> dict[str, Any]:
    refs = chosen()
    verify_seal(refs)
    expected = json.loads(REPORT.read_bytes())
    body = VERDICTS.read_bytes()
    rows = list(csv.DictReader(io.StringIO(body.decode()), delimiter="\t"))
    result = summary(refs, rows, expected["rules_sha256"], body)
    if expected != result:
        raise ValueError("Assessment receipts changed")
    if rules is not None:
        if digest(rules) != result["rules_sha256"]:
            raise ValueError("Proposal snapshot changed")
        cases = assess(refs, passages(refs), rules)
        if len(cases) != len(rows) or any(
            row[field] != str(case[field])
            for row, case in zip(rows, cases, strict=True)
            for field in FIELDS
            if field in case
        ):
            raise ValueError("Published check covers a different rule or byte span")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rules", type=Path)
    parser.add_argument("--sha256")
    parser.add_argument("--decisions", type=Path)
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Check public decisions against private proposals when supplied.",
    )
    args = parser.parse_args()
    if args.verify:
        if args.decisions or args.sha256:
            parser.error("Verification uses the issued decision and proposal digests")
        print(json.dumps(verify(args.rules.read_bytes() if args.rules else None)["overall"]))
        return
    if not args.rules:
        if args.sha256 or args.decisions:
            parser.error("--rules is required for a new review")
        print(json.dumps(verify()["overall"]))
        return
    refs = chosen()
    verify_seal(refs)
    rules = args.rules.read_bytes()
    if digest(rules) != args.sha256:
        parser.error("Expected the registered proposal SHA-256")
    data = passages(refs)
    cases = assess(refs, data, rules)
    if not args.decisions:
        write(PRIVATE / "review-material.jsonl", b"".join(encode(r) for r in cases), private=True)
        print(f"{len(cases)} proposals across {len({c['app'] for c in cases})} sampled titles")
        return
    with args.decisions.open(encoding="utf-8", newline="") as stream:
        decisions = list(csv.DictReader(stream, delimiter="\t"))
    body = score(cases, decisions, data)
    rows = list(csv.DictReader(io.StringIO(body.decode()), delimiter="\t"))
    result = summary(refs, rows, args.sha256, body)
    if VERDICTS.exists() or REPORT.exists():
        raise ValueError("The proposal assessment was already issued")
    write(VERDICTS, body)
    write(REPORT, (json.dumps(result, indent=2) + "\n").encode())
    print(json.dumps(verify()["overall"]))


if __name__ == "__main__":
    main()
