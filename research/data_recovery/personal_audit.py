"""Freeze all personal action proposals and audit the approved set with two isolated readers."""

import argparse
import re
from collections import Counter
from decimal import Decimal
from pathlib import Path

from research.label_recovery.panel import check

from . import (
    audit_table,
    direct_stage,
    index_report,
    link_audit,
    personal_reader,
    public_audit,
    review_census,
    single_audit,
    work,
)
from . import personal_trial as trial
from .queue import file_hash
from .receipts import canonical, digest
from .restore import ROOT
from .run import save

HEAD = ("id", "stratum", "verdict", "binding")
VETO = {"no-topic", *("check-" + k for k in personal_reader.CHECKS)}
GRADED = VETO | {"supported"}
OUTCOMES = GRADED | {
    "transport",
    "skipped",
    "shape",
    "anchors",
    "schema",
    "unsafe",
    "incomplete",
    "invalid-check",
    "invalid-card",
}


def rank(wave, purpose, key):
    return digest(f"FunAtlas/personal/v1/{wave}/{purpose}/{key}".encode())


def mask(wave, key):
    return rank(wave, "mask", key)[:16]


def binding(key, app, document, span, proposal, topic, request, review):
    return digest(canonical([key, app, document, span, proposal, topic, request, review]))


def deal(wave, rows):
    """Include every complete approval, plus a fixed draw of negative decisions."""
    passed = [uid for uid, r in rows.items() if r["verdict"] == "supported"]
    held = [uid for uid, r in rows.items() if r["verdict"] in VETO]
    held.sort(key=lambda u: rank(wave, "control", u))
    ids = sorted(passed + held[: len(passed) // 4], key=lambda u: rank(wave, "deal", u))
    n = (len(ids) + 219) // 220
    return {f"personal-{wave}-{i + 1}": ids[i::n] for i in range(n)}


def proposals(wave, tasks, records):
    rows, cases, candidates = {}, {}, {}
    for (item, tag, ref), r in zip(tasks, records, strict=True):
        check(
            item.key == r["key"] == ref["item"] and r["outcome"] in OUTCOMES and tag in trial.TAGS,
            "Changed action or unknown stratum",
        )
        if r["outcome"] not in GRADED:
            continue
        uid = mask(wave, item.key)
        proposal = r["proposal"]
        check(
            uid not in rows
            and r["request"] != r["review"]
            and all(link_audit.sha(r[k]) for k in ("request", "review"))
            and set(r["checks"]) == set(personal_reader.CHECKS)
            and all(type(v) is bool for v in r["checks"].values())
            and (r["topic"] is None or r["topic"] in personal_reader.CODES)
            and r["outcome"]
            == next(
                ("check-" + k for k in personal_reader.CHECKS if not r["checks"][k]),
                "supported" if r["topic"] else "no-topic",
            ),
            "Changed action check",
        )
        token = binding(
            item.key,
            ref["app"],
            ref["document"],
            ref["span"],
            proposal,
            r["topic"],
            r["request"],
            r["review"],
        )
        rows[uid] = dict(id=uid, stratum=tag, verdict=r["outcome"], binding=token)
        cases[uid] = dict(id=uid, passage=item.passage, topic=r["topic"], **proposal)
        candidates[uid] = ref, r
    return rows, cases, candidates


def prepare(wave, tasks, records, *, write):
    _, run, table, draw, *_ = trial.paths(wave)
    rows, cases, candidates = proposals(wave, tasks, records)
    lines = ["\t".join(HEAD), *["\t".join(rows[uid][k] for k in HEAD) for uid in sorted(rows)]]
    review_census.freeze(table, ("\n".join(lines) + "\n").encode("ascii"), write)
    packets, meta = {}, {}
    for name, ids in deal(wave, rows).items():
        path = ROOT / "audit" / name / "packet.jsonl"
        work.check_file(path)
        check(write or path.is_file(), "Missing action packet")
        packets[name] = [cases[uid] for uid in ids]
        save(path, packets[name])
        meta[name] = dict(count=len(ids), sha256=file_hash(path))
    proof = dict(
        method=file_hash(Path(__file__)),
        run=file_hash(run),
        proposals=file_hash(table),
        packets=meta,
    )
    review_census.freeze(draw, canonical(proof) + b"\n", write)
    return packets, candidates


def reconcile(seal, stats, rows):
    """Every attempted reading has one charge or unresolved reservation."""
    outcomes = Counter(stats["outcomes"])
    charge = stats["incremental"]
    stages = charge["stages"]
    n, checks = stats["count"], stages.get("personal-check", 0)
    held = outcomes["transport"]
    expected = len(rows) + outcomes["invalid-check"] + outcomes["invalid-card"]
    check(
        link_audit.sha(stats["output"])
        and link_audit.sha(charge["receipts"])
        and index_report.counts(outcomes, OUTCOMES, sparse=True)
        and index_report.counts(stages, {"personal-draft", "personal-check"}, sparse=True)
        and set(seal["strata"]) == set(stats["strata"]) == set(trial.TAGS)
        and all(
            re.fullmatch("[0-9a-f]{16}", uid)
            and r["stratum"] in trial.TAGS
            and r["verdict"] in GRADED
            and link_audit.sha(r["binding"])
            for uid, r in rows.items()
        )
        and len({r["binding"] for r in rows.values()}) == len(rows)
        and n == outcomes.total() == seal["selected"]["count"] == stages.get("personal-draft", 0)
        and n + sum(seal["removed"].values()) == seal["retained"]["count"]
        and expected <= checks <= expected + held,
        "Action count mismatch",
    )
    totals = Counter()
    for tag in trial.TAGS:
        split = Counter(stats["strata"][tag])
        totals.update(split)
        check(
            index_report.counts(split, OUTCOMES, sparse=True)
            and split.total() == seal["strata"][tag]
            and Counter(r["verdict"] for r in rows.values() if r["stratum"] == tag)
            == Counter({k: split[k] for k in GRADED}),
            "Inconsistent action stratum",
        )
    check(totals == outcomes, "Inconsistent action outcomes")
    est = charge["estimate"]
    confirmed, reserve = Decimal(est["confirmed_cny"]), Decimal(est["reserved_cny"])
    check(
        index_report.counts(est["status"], link_audit.STATUSES, sparse=True)
        and est["attempts"] == est["distinct_requests"] == sum(est["status"].values()) == n + checks
        and est["status"].get("complete", 0)
        == est["peak_calls"] + est["off_peak_calls"]
        == n + checks - held
        and outcomes["incomplete"]
        <= est["non_stop"]
        <= outcomes["incomplete"] + outcomes["invalid-check"]
        and 0 <= est["cached_tokens"] <= est["prompt_tokens"]
        and est["generated_tokens"] >= 0
        and confirmed >= 0
        and (reserve > 0 if held else reserve == 0)
        and confirmed + reserve == Decimal(est["upper_cny"]),
        "Inconsistent action expenses",
    )


def summarize(rows, votes):
    groups = {}
    for group, include in (("pass", {"supported"}), ("held", VETO)):
        ids = [uid for uid in votes if rows[uid]["verdict"] in include]
        if not ids:
            continue
        details = dict(total=audit_table.by_group(ids, votes))
        for tag in trial.TAGS:
            subset = [uid for uid in ids if rows[uid]["stratum"] == tag]
            if subset:
                details[tag] = audit_table.by_group(subset, votes)
        groups[group] = details
    approved = {uid for uid, r in rows.items() if r["verdict"] == "supported"}
    check(approved <= votes.keys(), "Incomplete paired action grades")
    selected = approved & direct_stage.unanimous(votes)
    return dict(
        groups=groups, approved=len(approved), graded=len(votes), full=len(selected)
    ), selected


def assess(wave, raw, readers):
    inputs, summary, table, draw, *_ = trial.paths(wave)
    seal, stats, proof = map(index_report.read_json, (inputs, summary, draw))
    rows = public_audit.table(table, proof["proposals"], HEAD)
    check(
        all(seal.get(k) == v for k, v in trial.protocol(wave).items())
        and proof["method"] == file_hash(Path(__file__))
        and stats["seal"] == file_hash(inputs)
        and proof["run"] == file_hash(summary),
        "Changed source, procedure or receipts",
    )
    reconcile(seal, stats, rows)
    panels = deal(wave, rows)
    packets = proof["packets"]
    votes = {
        uid: public_audit.score_pair(row)
        for uid, row in public_audit.parse_table(raw, single_audit.VOTE).items()
    }
    check(
        panels.keys() == packets.keys()
        and all(
            p["count"] == len(panels[name]) and link_audit.sha(p["sha256"])
            for name, p in packets.items()
        )
        and readers.keys() == {f"{name}-{side}" for name in panels for side in ("a", "b")}
        and all(map(link_audit.sha, readers.values()))
        and votes.keys() == {uid for ids in panels.values() for uid in ids}
        and raw == review_census.table(votes),
        "Missing or changed action votes",
    )
    info, selected = summarize(rows, votes)
    report = dict(wave=wave, draw=file_hash(draw), ratings=digest(raw), readers=readers, **info)
    return report, {uid: rows[uid] for uid in sorted(selected)}


def verified(wave):
    *_, ratings, summary = trial.paths(wave)
    doc = index_report.read_json(summary)
    expected, accepted = assess(wave, ratings.read_bytes(), doc["readers"])
    check(
        not ratings.is_symlink() and canonical(doc) == canonical(expected), "Changed action audit"
    )
    return expected, accepted


def public(wave):
    return verified(wave)[0]


def run(wave, *, packets=False, write=False, workers=8):
    tasks, records = trial.extract(wave, workers=workers)
    batch, candidates = prepare(wave, tasks, records, write=write)
    if packets:
        print(wave, {k: len(v) for k, v in batch.items()})
        return {}
    *_, ratings, summary = trial.paths(wave)
    raw, _, readers = review_census.grade(batch)
    info, selected = assess(wave, raw, readers)
    review_census.freeze(ratings, raw, write)
    review_census.freeze(summary, canonical(info) + b"\n", write)
    check(verified(wave) == (info, selected), "Action publication mismatch")
    print(wave, {k: info[k] for k in ("approved", "graded", "full")})
    return {uid: candidates[uid] for uid in selected}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("wave", choices=trial.WAVES)
    cli.add_argument("--packets", action="store_true")
    cli.add_argument("--write", action="store_true")
    cli.add_argument("--workers", type=int, choices=range(1, 41), default=8)
    run(**vars(cli.parse_args()))
