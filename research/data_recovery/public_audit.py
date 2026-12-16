"""Recompute the public part of a masked source audit without text, API credentials or private ledgers."""

import csv
import re
from collections import Counter
from pathlib import Path

from research.label_recovery.panel import check
from scripts.studio.field.decision_ledger import decode

from . import audit_table, claim_audit
from .claim_report import AUDITS, ENDPOINTS
from .queue import file_hash
from .receipts import digest

HEAD = (
    "id",
    "group",
    "origin",
    "genre",
    "language",
    "outcome",
    "mode",
    "topic",
    "a_support",
    "a_useful",
    "a_fields",
    "b_support",
    "b_useful",
    "b_fields",
)


def table(path, sha, header, key="id"):
    data = path.read_bytes()
    check(not path.is_symlink() and digest(data) == sha, "Changed public table")
    return parse_table(data, header, key)


def parse_table(data, header, key="id"):
    lines = data.decode("ascii").splitlines()
    check(
        bool(lines) and all(line.count("\t") == len(header) - 1 for line in lines), "Malformed row"
    )
    reader = csv.DictReader(lines, delimiter="\t", quoting=csv.QUOTE_NONE, strict=True)
    check(reader.fieldnames == list(header), "Changed public header")
    rows = {}
    for r in reader:
        check(r[key] not in rows and all(r.values()), "Duplicate or incomplete public row")
        rows[r[key]] = r
    return rows


def score_pair(row):
    votes = []
    for reader in ("a", "b"):
        triple = [row[reader + "_" + part] for part in ENDPOINTS[:3]]
        check(set(triple) <= {"0", "1"}, "Invalid vote")
        s, u, f = map(int, triple)
        votes.append((s, u, f, s * u, s * u * f))
    return tuple(votes)


def reconstruct(rows):
    votes = {}
    groups = {"passed": [], "held": []}
    for k, row in rows.items():
        check(
            bool(re.fullmatch("[a-f0-9]{16}", k))
            and row["id"] == k
            and row["group"] in groups
            and (row["group"] == "passed") == (row["outcome"] == "supported"),
            "Invalid masked assessment",
        )
        groups[row["group"]].append(k)
        votes[k] = score_pair(row)
    check(all(groups.values()), "Missing an audit group")
    return votes, {k: audit_table.by_group(ids, votes) for k, ids in groups.items()}


def audit(name):
    check(bool(re.fullmatch("[a-z0-9-]+", name)), "Invalid panel")
    sample = AUDITS / (name + ".json")
    inputs = AUDITS / (name + "-sources.json")
    result = AUDITS / (name + "-results.json")
    seal = decode(sample.read_bytes())
    report = decode(result.read_bytes())
    check(
        seal["parents"] == {inputs.name: file_hash(inputs)}
        and seal["code"] == file_hash(Path(claim_audit.__file__))
        and report["sha256"]["packet_seal"] == file_hash(sample)
        and report["questions"] == list(ENDPOINTS),
        "Unbound source audit",
    )
    rows = table(AUDITS / (name + "-ratings.tsv"), report["sha256"]["ratings"], HEAD)
    votes, scores = reconstruct(rows)
    source = decode(inputs.read_bytes())
    check(
        report["agreement"] == scores
        and seal["counts"] == Counter(r["group"] for r in rows.values())
        and report["qualified"] is audit_table.test_rule(scores["passed"])
        and report["groups"]["all"]["drawn"] == sum(report["outcome"].values()) == source["rows"]
        and report["groups"]["all"]["passed"] == report["outcome"].get("supported", 0),
        "Audit totals do not reproduce",
    )
    return source, report, rows, votes
