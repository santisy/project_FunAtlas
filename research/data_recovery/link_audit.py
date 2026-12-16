"""Replay an interaction cohort offline and publish only individually endorsed highlights."""

import re
from collections import Counter
from decimal import Decimal
from functools import cache
from pathlib import Path
from types import MappingProxyType

from funatlas.flash import payload, request_digest
from funatlas.studio.depth import current_pack
from funatlas.studio.updates import decode as decode_update
from research.label_recovery.panel import check
from scripts.studio.field.decision_ledger import decode

from . import (
    audit_table,
    cohort_expenses,
    direct_stage,
    index_report,
    interactions,
    link_stage,
    public_audit,
    review_census,
    single_audit,
    supplement,
)
from .queue import file_hash
from .receipts import canonical, digest

DEST = Path("eval/v05/interactions")
OUTCOMES = {
    "supported",
    "skipped",
    "incomplete",
    "schema",
    "bounds",
    "invalid-review",
    "transport",
    *interactions.CHECKS,
}
ENTRY = {"key", "statement_sha256", "document", "passage", "link", "request", "review"}
STATUSES = {"complete", "unsettled", *(f"http-{n}" for n in (408, 429, 500, 502, 503, 504))}


def path(stage):
    check(stage in link_stage.STAGES, "Unknown interaction stage")
    return DEST / f"{stage}.jsonl"


def encode(entries):
    return b"".join(canonical(entries[k]) + b"\n" for k in sorted(entries))


def sha(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value) is not None


@cache
def named_games():
    """The first 40 games retain their original keys in every later field edition."""
    return MappingProxyType({app: game.key for app, game in current_pack().games.items()})


def bound_review(item):
    source, note = item.source, item.note
    game = named_games().get(item.app, f"g{item.app}")
    return (
        source.game == game
        and source.channel == "review"
        and source.sha256 == note.digest
        and source.key == note.source == f"{game}-r{note.digest[:14]}"
        and note.key == f"{source.key}-{note.span.sha256[:10]}"
        and note.experience is not None
        and not note.experience.condition
        and not note.experience.response
    )


def cohort(stage, seal):
    """Recover the original stage alone, even when serving a later edition of the pack."""
    grades, proof = link_stage.identity(stage, seal["release"])
    check(sha(seal["tasks"]) and seal == dict(proof, tasks=seal["tasks"]), "Changed link study")
    folder = supplement.DEST / stage
    meta = index_report.read_json(folder / "manifest.json")
    files = meta["files"]
    updates = sorted(name for name in files if name.startswith("update-"))
    check(
        meta["stage"] == stage
        and folder.resolve() == folder.absolute()
        and meta["child"] == proof["revision"]
        and not (folder / "reviews.tsv").is_symlink()
        and files["reviews.tsv"] == file_hash(folder / "reviews.tsv")
        and updates == [f"update-{i + 1:03d}.json" for i in range(len(updates))],
        "Changed review stage",
    )
    parent = meta["parent"]
    members = {}
    for name in updates:
        source = folder / name
        raw = source.read_bytes()
        delta = decode_update(raw)
        check(
            not source.is_symlink()
            and digest(raw) == files[name]
            and delta.historical
            and delta.parent == parent,
            "Displaced review update",
        )
        parent = files[name]
        for item in delta.observations:
            note = item.note
            uid = link_stage.mask(stage, note.key)
            check(uid not in members and bound_review(item), "Repeated or unbound review")
            members[uid] = item
    check(
        parent == meta["child"]
        and [item.note.key for item in members.values()] == list(grades)
        and len({item.note.digest for item in members.values()}) == len(members)
        and len({item.note.span.sha256 for item in members.values()}) == len(members),
        "Different interaction population",
    )
    return members


def validate_run(stats, n, status):
    """Reconcile both reads, including failures before a proposal can receive a vote."""
    outcomes = stats["outcomes"]
    counts = Counter(status.values())
    cost = stats["cost"]
    stages = cost["stages"]
    checks = stages.get("interaction-review", 0)
    required = len(status) + outcomes.get("invalid-review", 0)
    held = outcomes.get("transport", 0)
    check(
        stats.keys() == {"seal", "output", "rows", "outcomes", "cost"}
        and cost.keys() == {"receipts", "stages", "estimate"}
        and sha(stats["output"])
        and sha(cost["receipts"])
        and index_report.counts(outcomes, OUTCOMES, sparse=True)
        and type(stats["rows"]) is int
        and n == stats["rows"] == sum(outcomes.values())
        and counts["pass"] == outcomes.get("supported", 0)
        and counts["veto"] == sum(outcomes.get(k, 0) for k in interactions.CHECKS)
        and index_report.counts(
            stages, {"interaction-highlight", "interaction-review"}, sparse=True
        )
        and stages.get("interaction-highlight", 0) == n
        and required <= checks <= required + held,
        "Inconsistent interaction outcomes",
    )
    estimate = cost["estimate"]
    incomplete = outcomes.get("incomplete", 0)
    completed = n + checks - held
    confirmed = Decimal(estimate["confirmed_cny"])
    reserved = Decimal(estimate["reserved_cny"])
    check(
        index_report.counts(estimate["status"], STATUSES, sparse=True)
        and estimate["attempts"]
        == estimate["distinct_requests"]
        == sum(estimate["status"].values())
        == n + checks
        and estimate["status"].get("complete", 0) == completed
        and estimate["peak_calls"] + estimate["off_peak_calls"] == completed
        and incomplete <= estimate["non_stop"] <= incomplete + outcomes.get("invalid-review", 0)
        and 0 <= estimate["cached_tokens"] <= estimate["prompt_tokens"]
        and estimate["generated_tokens"] >= 0
        and confirmed >= 0
        and (reserved > 0 if held else reserved == 0)
        and confirmed + reserved == Decimal(estimate["upper_cny"]),
        "Inconsistent interaction receipts",
    )


def assess(stage, raw, readers):
    inputs, receipt, table, draw, *_ = link_stage.paths(stage)
    seal = index_report.read_json(inputs)
    members = cohort(stage, seal)
    stats = index_report.read_json(receipt)
    proof = index_report.read_json(draw)
    rows = public_audit.table(table, proof["proposals"], link_stage.HEAD)
    status = {uid: row["verdict"] for uid, row in rows.items()}
    check(
        proof.keys() == {"run", "proposals", "packets"}
        and stats["seal"] == file_hash(inputs)
        and proof["run"] == file_hash(receipt)
        and rows.keys() <= members.keys()
        and all(sha(r["binding"]) and r["kind"] in interactions.TYPES for r in rows.values())
        and len({r["binding"] for r in rows.values()}) == len(rows),
        "Changed interaction proposal or cohort",
    )
    validate_run(stats, len(members), status)
    panels = link_stage.split(stage, status)
    packets = proof["packets"]
    scores = public_audit.parse_table(raw, single_audit.VOTE)
    votes = {uid: public_audit.score_pair(r) for uid, r in scores.items()}
    check(
        packets.keys() == panels.keys()
        and all(
            p.keys() == {"count", "sha256"}
            and type(p["count"]) is int
            and p["count"] == len(panels[name])
            and sha(p["sha256"])
            for name, p in packets.items()
        )
        and readers.keys() == {f"{name}-{side}" for name in panels for side in ("a", "b")}
        and all(map(sha, readers.values()))
        and votes.keys() == {uid for ids in panels.values() for uid in ids}
        and raw == review_census.table(votes),
        "Incomplete interaction draw or votes",
    )
    groups = {}
    for label in ("pass", "veto"):
        sample = [uid for uid in votes if status[uid] == label]
        if sample:
            groups[label] = audit_table.by_group(sample, votes)
    passed = {uid for uid in rows if status[uid] == "pass"}
    selected = passed & direct_stage.unanimous(votes)
    types = Counter(rows[uid]["kind"] for uid in selected)
    counts = {
        "notes": len(members),
        "pass": len(passed),
        "veto": len(rows) - len(passed),
        "graded": len(votes),
        "published": len(selected),
        "withheld": len(passed) - len(selected),
    }
    report = dict(
        stage=stage,
        release=seal["release"],
        draw=file_hash(draw),
        readers=readers,
        ratings=digest(raw),
        counts=counts,
        groups=groups,
        types={kind: types[kind] for kind in interactions.TYPES},
    )
    return report, members, {uid: rows[uid] for uid in sorted(selected)}


def projection(members, selected, records):
    """Verify the complete admission set and rebuild every field from its original binding."""
    check(records.keys() == selected.keys(), "Missing or extra interaction")
    entries, receipts = {}, set()
    for uid, decision in selected.items():
        note, row = members[uid].note, records[uid]
        link, request, review = row["link"], row["request"], row["review"]
        check(
            note.key == row["key"]
            and isinstance(link, dict)
            and link.keys() == {"cue", "result", "type"}
            and link["type"] == decision["kind"]
            and all(
                isinstance(link[k], list)
                and len(link[k]) == 2
                and all(type(i) is int for i in link[k])
                and 0 <= link[k][0] < link[k][1] <= len(note.statement)
                for k in ("cue", "result")
            ),
            "Invalid interaction target or bounds",
        )
        pair = interactions.expand(note.statement, link)
        binding = [note.key, note.statement, note.span.sha256, link, request, review]
        body = payload(
            interactions.WRITER,
            canonical({"note": note.statement}).decode(),
            limit=400,
            output="json_object",
        )
        check(
            interactions.parse(note.statement, canonical(pair).decode()).get("link") == link
            and request == request_digest(body)
            and sha(review)
            and request != review
            and not receipts.intersection((request, review))
            and decision["binding"] == digest(canonical(binding)),
            "Changed interaction or receipt binding",
        )
        receipts.update((request, review))
        entries[note.key] = dict(
            key=note.key,
            statement_sha256=digest(note.statement.encode()),
            document=note.digest,
            passage=note.span.sha256,
            link=link,
            request=request,
            review=review,
        )
    return entries


def public(stage, pack):
    """Re-score the public files against the supplied pack without reading any private data."""
    *_, ratings, summary = link_stage.paths(stage)
    audit = index_report.read_json(summary)
    target = path(stage)
    check(
        target.resolve() == target.absolute() and target.is_file() and not ratings.is_symlink(),
        "Missing or linked interaction artifact",
    )
    report, members, selected = assess(stage, ratings.read_bytes(), audit["readers"])
    for item in members.values():
        key = item.note.key
        check(
            pack.apps.get(key) == item.app
            and pack.notes.get(key) == item.note
            and pack.sources.get(item.note.source) == item.source,
            "Interaction moved to a different note, source or game",
        )
    raw = target.read_bytes()
    records = {}
    for line in raw.splitlines():
        row = decode(line)
        check(isinstance(row, dict) and row.keys() == ENTRY, "Invalid public interaction fields")
        uid = link_stage.mask(stage, row["key"])
        check(uid not in records, "Repeated public interaction")
        records[uid] = row
    entries = projection(members, selected, records)
    report["index"] = digest(raw)
    check(
        raw == encode(entries) and canonical(report) == canonical(audit),
        "Changed public interaction index or audit",
    )
    return report, entries


def run(stage, release, *, write=False):
    records, packets = link_stage.run(stage, release, live=False)
    body, votes, readers = review_census.grade(packets)
    report, members, selected = assess(stage, body, readers)
    approved = {
        uid: records[uid]
        for uid in direct_stage.unanimous(votes)
        if records[uid]["outcome"] == "supported"
    }
    check(release == report["release"], "Wrong interaction release")
    entries = projection(members, selected, approved)
    raw = encode(entries)
    report["index"] = digest(raw)
    *_, ratings, summary = link_stage.paths(stage)
    review_census.freeze(ratings, body, write)
    review_census.freeze(path(stage), raw, write)
    review_census.freeze(summary, canonical(report) + b"\n", write)
    print(stage, report["counts"], report["types"])
    return report, entries


def main(argv=None):
    cli = cohort_expenses.Parser(description=__doc__, allow_abbrev=False)
    cli.add_argument("stage", choices=link_stage.STAGES)
    cli.add_argument("release")
    cli.add_argument("--write", action="store_true")
    try:
        run(**vars(cli.parse_args(argv)))
    except Exception:
        # File and parser errors can reveal private passages, paths or reader reasons.
        print("Interaction audit verification failed")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
