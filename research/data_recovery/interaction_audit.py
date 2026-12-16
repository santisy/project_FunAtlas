"""Mask model decisions and measure agreement on the passage, design relevance and exact roles."""

import argparse
import re
from collections import Counter
from pathlib import Path

from research.label_recovery.panel import check

from . import (
    audit_table,
    format_audit,
    index_report,
    interactions,
    public_audit,
    review_census,
    work,
)
from .claim_report import AUDITS
from .queue import file_hash
from .receipts import canonical, digest
from .restore import ROOT
from .run import save


def paths(part):
    check(part in interactions.PARTS, "Unknown interaction cohort")
    return tuple(
        AUDITS / f"interactions-{part}{end}"
        for end in (".json", "-packet.json", "-votes.tsv", "-audit.json")
    )


def select(part, cases):
    def rank(label, ids):
        return sorted(
            ids, key=lambda uid: (digest(f"interaction/{part}/{label}/{uid}".encode()), uid)
        )

    approved = rank("pass", (k for k, v in cases.items() if v == "pass"))[:160]
    rejected = rank("veto", (k for k, v in cases.items() if v == "veto"))[:60]
    return rank("mixed", approved + rejected)


def prepare(part, tasks, results):
    items = {}
    statuses = {}
    for task, result in zip(tasks, results, strict=True):
        key = task["key"]
        check(result["key"] == key, "Wrong source for a link")
        if "link" not in result or "checks" not in result:
            check(result["outcome"] != "supported", "Unsupported approval")
            continue
        uid = digest(f"interaction/{part}/blind/{key}".encode())[:16]
        check(uid not in items, "Repeated observation")
        pair = interactions.expand(task["note"], result["link"])
        check(
            interactions.parse(task["note"], canonical(pair).decode()).get("link") == result["link"]
            and set(result["checks"]) == set(interactions.CHECKS)
            and all(v in {"yes", "no", "unclear"} for v in result["checks"].values())
            and (result["outcome"] == "supported")
            == all(v == "yes" for v in result["checks"].values()),
            "Unbound pair or altered verdict",
        )
        items[uid] = dict(id=uid, passage=task["passage"], note=task["note"], **pair)
        statuses[uid] = "pass" if result["outcome"] == "supported" else "veto"
    order = select(part, statuses)
    check(order, "No interaction proposals")
    return statuses, [items[uid] for uid in order]


def proof(part, statuses, packet):
    return dict(
        part=part,
        run=file_hash(paths(part)[0]),
        population=digest(canonical(statuses)),
        method=file_hash(Path(__file__)),
        size=len(select(part, statuses)),
        packet=packet,
    )


def result(part, raw, readers):
    run, manifest, _, _ = paths(part)
    packet = index_report.read_json(manifest)
    stats = index_report.read_json(run)
    rows = public_audit.parse_table(raw, format_audit.HEADER)
    statuses = {uid: r["outcome"] for uid, r in rows.items()}
    order = select(part, statuses)
    check(
        set(statuses.values()) <= {"pass", "veto"}
        and all(re.fullmatch("[a-f0-9]{16}", k) for k in rows)
        and len(rows) <= stats["notes"]
        and Counter(statuses.values())["pass"] == stats["outcomes"].get("supported", 0)
        and len(order) == packet["size"] > 0
        and re.fullmatch("[a-f0-9]{64}", packet["packet"])
        and packet == proof(part, statuses, packet["packet"])
        and set(readers) == {f"interactions-{part}-{r}" for r in ("a", "b")}
        and all(re.fullmatch("[a-f0-9]{64}", v) for v in readers.values()),
        "Changed selection, run or packet",
    )
    votes = {
        uid: public_audit.score_pair(r)
        for uid, r in rows.items()
        if any(r[k] != "-" for k in format_audit.HEADER[-6:])
    }
    check(
        votes.keys() == set(order) and raw == format_audit.encode(statuses, votes),
        "Missing, changed or extra grades",
    )
    agreement = {}
    for label in ("pass", "veto"):
        sample = [uid for uid in order if statuses[uid] == label]
        if sample:
            agreement[label] = audit_table.by_group(sample, votes)
    qualified = (
        part == "confirmation"
        and "pass" in agreement
        and agreement["pass"]["all_three"]["n"] >= 120
        and audit_table.test_rule(agreement["pass"])
    )
    return dict(
        part=part,
        populations={v: sum(x == v for x in statuses.values()) for v in ("pass", "veto")},
        ratings=digest(raw),
        readers=readers,
        draw=file_hash(manifest),
        groups=agreement,
        qualified=qualified,
    )


def public(part):
    _, _, votes, report = paths(part)
    record = index_report.read_json(report)
    check(
        not votes.is_symlink() and record == result(part, votes.read_bytes(), record["readers"]),
        "Changed public audit",
    )
    return record


def run(part, *, packet=False, write=False):
    _, seal, ratings, report = paths(part)
    statuses, items = prepare(part, *interactions.run(part))
    name = f"interactions-{part}"
    path = ROOT / "audit" / name / "packet.jsonl"
    work.check_file(path)
    check((packet and write) or path.is_file(), "Missing masked packet")
    save(path, items)
    record = proof(part, statuses, file_hash(path))
    review_census.freeze(seal, canonical(record) + b"\n", packet and write)
    if packet:
        print(name, len(items), file_hash(path))
        return
    _, votes, readers = review_census.grade({name: items})
    data = format_audit.encode(statuses, votes)
    audit = result(part, data, readers)
    review_census.freeze(ratings, data, write)
    review_census.freeze(report, canonical(audit) + b"\n", write)
    check(public(part) == audit, "Unreproducible audit")
    print(
        part,
        audit["qualified"],
        {
            k: (
                g["all_three"]["n"],
                g["supported_and_useful"]["both_yes"],
                g["all_three"]["both_yes"],
            )
            for k, g in audit["groups"].items()
        },
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("part", choices=interactions.PARTS)
    cli.add_argument("--write", action="store_true")
    cli.add_argument("--packet", action="store_true")
    run(**vars(cli.parse_args()))
