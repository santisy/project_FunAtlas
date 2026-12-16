"""Replay a complete announcement sample and publish masked decisions and paired readings."""

import argparse
import re
from collections import Counter
from pathlib import Path

from research.label_recovery.panel import check, same_or_new
from scripts.studio.field.decision_ledger import decode

from . import (
    audit_table,
    expansion,
    news_changes,
    news_draw,
    news_inventory,
    news_screen,
    public_audit,
)
from .claim_report import AUDITS
from .queue import file_hash
from .receipts import canonical, digest

FIELDS = ("id", "route", "proposal", "outcome", "binding", *public_audit.HEAD[-6:])
ROUTES = {"prioritize", "retain", "defer", "blocked", "invalid", "transport"}
UNREAD = ["-"] * 6


def paths(part):
    check(part in news_screen.COHORTS, "Unknown news sample")
    return tuple(
        AUDITS / f"news-{part}-{end}" for end in ("draw.json", "ratings.tsv", "results.json")
    )


def binding(part, record, evidence):
    """Bind a supported proposal to its provider requests without disclosing source text."""
    return digest(
        canonical(
            [
                news_draw.identifier(part, record["key"]),
                record["route"],
                record["screen"],
                record["request"],
                record["final_request"],
                record["proposal"],
                record["proof"],
                evidence,
            ]
        )
    )


def table(part, results, votes, evidence):
    lines = ["\t".join(FIELDS)]
    for record in results:
        uid = news_draw.identifier(part, record["key"])
        grade = [str(i) for report in votes[uid] for i in report[:3]] if uid in votes else UNREAD
        receipt = (
            binding(part, record, evidence[record["key"]])
            if record["outcome"] == "supported"
            else "-"
        )
        lines.append(
            "\t".join(
                [
                    uid,
                    record["route"],
                    str(int("proposal" in record)),
                    record["outcome"],
                    receipt,
                    *grade,
                ]
            )
        )
    return ("\n".join(lines) + "\n").encode("ascii")


def assess(part, rows):
    """Recompute the exact sample before accepting any vote or eligibility decision."""
    candidates = {}
    votes = {}
    for uid, row in rows.items():
        passed = row["outcome"] == "supported"
        check(
            re.fullmatch("[0-9a-f]{16}", uid)
            and uid == row["id"]
            and row["route"] in ROUTES
            and re.fullmatch("[a-z-]{2,38}", row["outcome"])
            and row["proposal"] in {"0", "1"}
            and (re.fullmatch("[0-9a-f]{64}", row["binding"]) if passed else row["binding"] == "-"),
            "Invalid masked change",
        )
        if row["proposal"] == "1":
            check(row["route"] in {"prioritize", "retain", "defer"}, "No valid screening receipt")
            candidates[uid] = passed
        else:
            check(not passed, "No proposed change")
        if [row[k] for k in FIELDS[-6:]] != UNREAD:
            votes[uid] = public_audit.score_pair(row)
    panels = news_draw.groups(part, candidates)
    check(
        votes.keys() == {uid for ids in panels.values() for uid in ids},
        "Incomplete or changed draw",
    )
    summary = {}
    for label, passed in (("candidate", True), ("control", False)):
        sample = [k for k in votes if candidates[k] is passed]
        if sample:
            summary[label] = audit_table.by_group(sample, votes)
    qualified = "candidate" in summary and audit_table.test_rule(summary["candidate"])
    return panels, votes, dict(by_group=summary, qualified=qualified)


def eligible(part, rows, votes, *, qualified, prior):
    """Never infer a favorable vote for an unseen record or release a known disputed one."""
    result = {}
    for uid, row in rows.items():
        if row["outcome"] != "supported":
            continue
        if uid in votes:
            if len(votes[uid]) == 2 and all(tuple(v[:3]) == (1, 1, 1) for v in votes[uid]):
                result[uid] = "paired"
        elif part == "confirmation" and prior and qualified:
            result[uid] = "unsampled"
    return result


def summarize(part, raw, hashes):
    rows = public_audit.parse_table(raw, FIELDS)
    panels, votes, results = assess(part, rows)
    draw, _, _ = paths(part)
    method = news_draw.seals(part)
    info = decode(draw.read_bytes())
    start, stop = news_screen.COHORTS[part]
    sample = decode((expansion.PUBLIC / f"news-screen-{part}.json").read_bytes())
    run = decode((expansion.PUBLIC / f"news-changes-{part}.json").read_bytes())
    by_route = {
        key: dict(Counter(r["outcome"] for r in rows.values() if r["route"] == key))
        for key in sorted({r["route"] for r in rows.values()})
    }
    counts = Counter(r["outcome"] for r in rows.values())
    proposed = sum(r["proposal"] == "1" for r in rows.values())
    check(
        all(info[k] == v for k, v in method.items())
        and info["part"] == sample["part"] == run["part"] == part
        and sample["protocol"] == method["plan"]
        and sample["input"] == news_inventory.QUEUE_SHA
        and sample["methodology"] == file_hash(Path(news_screen.__file__))
        and sample["positions"] == [start, stop]
        and sample["routes"] == Counter(r["route"] for r in rows.values())
        and run["workflow"] == file_hash(Path(news_changes.__file__))
        and run["screen"] == method["screen"]
        and run["by_route"] == by_route
        and run["outcomes"] == counts
        and run["rows"] == len(rows) == sample["total"] == stop - start
        and run["proposed"] == info["population"] == proposed
        and info["supported"] == counts["supported"]
        and info["draw"]
        == Counter("candidate" if rows[k]["outcome"] == "supported" else "control" for k in votes)
        and {n: v["count"] for n, v in info["exports"].items()}
        == {n: len(x) for n, x in panels.items()}
        and set(hashes) == {f"{n}-{person}" for n in panels for person in ("a", "b")}
        and all(re.fullmatch("[0-9a-f]{64}", v) for v in hashes.values()),
        "Mismatch with the registered news inventory or provider run",
    )
    prior = part == "confirmation" and audit("pilot")[0]["qualified"]
    issued = eligible(part, rows, votes, qualified=results["qualified"], prior=prior)
    summary = dict(
        part=part,
        table=digest(raw),
        draw=file_hash(draw),
        readers=hashes,
        rows=len(rows),
        code=file_hash(Path(__file__)),
        permitted=dict(Counter(issued.values())),
        previous=file_hash(paths("pilot")[2]) if part == "confirmation" else None,
        **results,
    )
    return summary, rows, issued


def audit(part):
    _, ratings, summary = paths(part)
    data = summary.read_bytes()
    result = summarize(part, ratings.read_bytes(), decode(data)["readers"])
    check(data == canonical(result[0]) + b"\n", "Changed news audit")
    return result


def review(part, *, write=False):
    inputs, fragments, results = news_changes.run(part)
    packets, _ = news_draw.draw(part, fragments, results)
    votes, hashes = news_draw.readings(packets)
    evidence = {
        record["key"]: news_changes.observation(row, fragment, record).model_dump(mode="json")
        for row, fragment, record in zip(inputs, fragments, results, strict=True)
        if record["outcome"] == "supported"
    }
    raw = table(part, results, votes, evidence)
    computed = summarize(part, raw, hashes)
    _, path, report = paths(part)
    if write:
        same_or_new(path, raw)
        same_or_new(report, canonical(computed[0]) + b"\n")
    check(audit(part) == computed, "Private and public news checks disagree")
    print(part, computed[0]["qualified"], computed[0]["permitted"])
    return inputs, fragments, results, computed


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("part", choices=news_screen.COHORTS)
    cli.add_argument("--write", action="store_true")
    cli.add_argument("--public", action="store_true")
    args = cli.parse_args()
    if args.public:
        check(not args.write, "Public replay is read only")
        print(audit(args.part)[0])
    else:
        review(args.part, write=args.write)
