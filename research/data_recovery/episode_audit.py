"""Check all action approvals against two independent source readings."""

import argparse
import re
from collections import Counter
from decimal import Decimal
from pathlib import Path

from research.label_recovery.panel import check

from . import (
    audit_table,
    episode_draw,
    episode_reader,
    episode_trial,
    index_report,
    public_audit,
    review_census,
    single_audit,
)
from .queue import file_hash
from .receipts import canonical, digest


def decision(part, approved, full, useful, new):
    check(0 <= new <= full <= useful <= approved, "Inconsistent action results")
    if part == "development":
        return approved >= 16 and full >= 12
    check(part == "confirmation", "Unrecognized cohort")
    return (
        approved >= 60
        and 100 * useful >= 90 * approved
        and 100 * full >= 85 * approved
        and new >= 48
    )


def validate(part, stats, rows):
    n = episode_draw.SIZES[part]
    counts = Counter(r["verdict"] for r in rows.values())
    outcomes = stats["outcomes"]
    charges = stats["cost"]
    read = charges["stages"].get("episode-check", 0)
    data = charges["estimate"]
    complete = len(rows) + outcomes.get("incomplete-review", 0)
    check(
        stats["count"] == n == sum(outcomes.values()) == charges["stages"]["episode-write"]
        and counts["approved"] == outcomes.get("supported", 0)
        and counts["rejected"]
        == sum(outcomes.get("check-" + key, 0) for key in episode_reader.CHECKS)
        and complete <= read <= complete + outcomes.get("transport", 0)
        and n + read
        == data["attempts"]
        == data["distinct_requests"]
        == sum(data["status"].values())
        and data["status"].get("complete", 0) == n + read - outcomes.get("transport", 0)
        and data["non_stop"] <= outcomes.get("incomplete", 0) + outcomes.get("incomplete-review", 0)
        and 0 <= data["cached_tokens"] <= data["prompt_tokens"]
        and Decimal(data["confirmed_cny"]) + Decimal(data["reserved_cny"])
        == Decimal(data["upper_cny"]),
        "Incomplete action outcomes",
    )


def result(part, raw, readers):
    seal, summary, table, draw, *_ = episode_trial.paths(part)
    stats = index_report.read_json(summary)
    frame = index_report.read_json(draw)
    rows = public_audit.table(table, frame["proposals"], episode_trial.HEAD)
    status = {k: v["verdict"] for k, v in rows.items()}
    panels = episode_trial.split(part, status)
    assigned = {key for ids in panels.values() for key in ids}
    check(
        index_report.read_json(seal) == episode_trial.method(part)
        and stats["seal"] == file_hash(seal)
        and frame["run"] == file_hash(summary)
        and frame["packets"].keys() == panels.keys()
        and all(
            desc["count"] == len(panels[name]) and re.fullmatch("[a-f0-9]{64}", desc["sha256"])
            for name, desc in frame["packets"].items()
        )
        and set(readers) == {k + "-" + r for k in panels for r in "ab"}
        and all(re.fullmatch("[a-f0-9]{64}", v) for v in readers.values())
        and all(
            re.fullmatch("[a-f0-9]{16}", uid)
            and re.fullmatch("[a-f0-9]{64}", row["proof"])
            and row["language"] in {"english", "schinese"}
            and row["baseline"] in {"played", "wish", "rule", "opinion", "none"}
            for uid, row in rows.items()
        ),
        "Invalid episode records",
    )
    validate(part, stats, rows)
    grades = public_audit.parse_table(raw, single_audit.VOTE)
    votes = {k: public_audit.score_pair(row) for k, row in grades.items()}
    check(
        votes.keys() == assigned and raw == review_census.table(votes), "Missing or altered grades"
    )
    approved = sorted(k for k, v in status.items() if v == "approved")
    rejected = sorted(assigned - set(approved))
    scores = {}
    for label, ids in (("approved", approved), ("rejected", rejected)):
        if ids:
            scores[label] = audit_table.by_group(ids, votes)
    endorsed = [uid for uid in approved if all(reader[4] for reader in votes[uid])]
    new = sum(rows[k]["baseline"] != "played" for k in endorsed)
    core = sum(all(r[3] for r in votes[uid]) for uid in approved)
    return dict(
        part=part,
        method=file_hash(Path(__file__)),
        draw=file_hash(draw),
        votes=digest(raw),
        readers=readers,
        groups=scores,
        approved=len(approved),
        core=core,
        full=len(endorsed),
        without_prior_draft=new,
        prior_modes=dict(Counter(rows[k]["baseline"] for k in endorsed)),
        passed=decision(part, len(approved), len(endorsed), core, new),
    )


def public(part):
    *_, votes, summary = episode_trial.paths(part)
    report = index_report.read_json(summary)
    check(
        not votes.is_symlink() and report == result(part, votes.read_bytes(), report["readers"]),
        "Altered action audit",
    )
    return report


def run(part, *, write=False):
    packets = episode_trial.run(part)
    raw, _, readers = review_census.grade(packets)
    report = result(part, raw, readers)
    *_, votes, summary = episode_trial.paths(part)
    review_census.freeze(votes, raw, write)
    review_census.freeze(summary, canonical(report) + b"\n", write)
    check(public(part) == report, "Unreproducible episode scores")
    print(
        part,
        report["approved"],
        report["core"],
        report["full"],
        report["without_prior_draft"],
        report["passed"],
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("part", choices=episode_draw.SIZES)
    cli.add_argument("--write", action="store_true")
    run(**vars(cli.parse_args()))
