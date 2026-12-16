"""Keep recovery diagnostics separate from all original judgments and released supplements."""

import argparse
from collections import Counter
from pathlib import Path

from research.label_recovery.panel import check, same_or_new
from scripts.studio.field.decision_ledger import decode

from . import audit_table, format_trial, news_changes, news_draw, public_audit
from .cards import Card
from .claim_report import AUDITS
from .queue import file_hash
from .receipts import canonical, digest
from .restore import ROOT
from .run import save

HEADER = ("id", "outcome", *public_audit.HEAD[-6:])


def ordering(name, proposals):
    def rank(group, items):
        return sorted(
            items,
            key=lambda uid: (digest(f"FunAtlas/structure/{name}/{group}/{uid}".encode()), uid),
        )

    approved = [uid for uid, state in proposals.items() if state == "supported"]
    held = [uid for uid in proposals if proposals[uid] != "supported"]
    selected = rank("order", approved + rank("control", held)[: len(approved) // 4])
    count = (len(selected) + 239) // 240
    return {f"{name}-{i + 1}": selected[i::count] for i in range(count)}


def assemble(name, domain, tasks, records):
    cards = {}
    proposals = {}
    for (source, old), decision in zip(tasks, records, strict=True):
        check(source.key == old["key"] == decision["key"], "Misplaced format result")
        if "proposal" not in decision:
            check(decision["outcome"] != "supported", "No checked record")
            continue
        uid = digest(f"FunAtlas/structure/{name}/blind/{source.key}".encode())[:16]
        check(uid not in proposals, "Repeated candidate")
        if domain == "news":
            data = news_changes.message(source)
            check(decision["proposal"] == old["proposal"], "Proposal changed")
            data["proposal"] = decision["proposal"]
        else:
            data = dict(
                passage=source.passage, **Card.model_validate(decision["proposal"]).model_dump()
            )
        cards[uid] = dict(id=uid, **data)
        proposals[uid] = decision["outcome"]
    groups = ordering(name, proposals)
    return {k: [cards[v] for v in ids] for k, ids in groups.items()}, proposals


def encode(proposals, votes):
    rows = ["\t".join(HEADER)]
    for uid, code in sorted(proposals.items()):
        grades = (
            [str(i) for person in votes[uid] for i in person[:3]] if uid in votes else ["-"] * 6
        )
        rows.append("\t".join([uid, code, *grades]))
    return ("\n".join(rows) + "\n").encode()


def compute(name, raw, hashes):
    rows = public_audit.parse_table(raw, HEADER)
    samples = ordering(name, {uid: r["outcome"] for uid, r in rows.items()})
    votes = {
        uid: public_audit.score_pair(r)
        for uid, r in rows.items()
        if any(r[k] != "-" for k in HEADER[-6:])
    }
    check(
        set(votes) == {uid for group in samples.values() for uid in group},
        "Missing or repeated grade",
    )
    files, mask, _, _ = paths(name)
    registered = decode(files.read_bytes())
    info = decode(mask.read_bytes())
    counts = Counter(r["outcome"] for r in rows.values())
    check(
        registered["code"] == file_hash(Path(format_trial.__file__))
        and registered["plan"] == file_hash(format_trial.PLAN)
        and name == f"format-{registered['domain']}-{registered['part']}"
        and sum(registered["outcomes"].values()) == registered["selected"]
        and counts["supported"] == registered["outcomes"]["supported"]
        and not counts - Counter(registered["outcomes"])
        and info["proposals"] == digest(canonical({uid: r["outcome"] for uid, r in rows.items()}))
        and info["workflow"] == file_hash(Path(__file__))
        and info["original"] == file_hash(files)
        and {k: len(v) for k, v in samples.items()}
        == {k: r["count"] for k, r in info["packets"].items()}
        and set(hashes) == {f"{n}-{person}" for n in samples for person in ("a", "b")},
        "Invalid format audit",
    )
    groups = {}
    for label, passed in (("candidate", True), ("held", False)):
        keys = [uid for uid in votes if (rows[uid]["outcome"] == "supported") == passed]
        if keys:
            groups[label] = audit_table.by_group(keys, votes)
    return dict(readers=hashes, table=digest(raw), packet=file_hash(mask), groups=groups)


def paths(name):
    return tuple(
        AUDITS / (name + tail)
        for tail in (".json", "-packets.json", "-votes.tsv", "-assessment.json")
    )


def public(name):
    _, _, table, path = paths(name)
    report = path.read_bytes()
    summary = compute(name, table.read_bytes(), decode(report)["readers"])
    check(canonical(summary) + b"\n" == report, "Format audit changed")
    return summary


def run(domain, part, *, write=False, draw=False):
    name = f"format-{domain}-{part}"
    original, mask, table, report = paths(name)
    tasks, records = format_trial.run(domain, part)
    packets, proposals = assemble(name, domain, tasks, records)
    check(
        part != "development" or sum(v == "supported" for v in proposals.values()) >= 10,
        "Stop rule",
    )
    receipts = {}
    for group, packet in packets.items():
        path = ROOT / "audit" / group / "packet.jsonl"
        check(path.exists() or write, "Missing format packet")
        save(path, packet)
        receipts[group] = dict(packet=file_hash(path), count=len(packet))
    raw = (
        canonical(
            dict(
                original=file_hash(original),
                workflow=file_hash(Path(__file__)),
                packets=receipts,
                proposals=digest(canonical(proposals)),
            )
        )
        + b"\n"
    )
    if write:
        same_or_new(mask, raw)
    check(mask.read_bytes() == raw, "Format packet drift")
    print(receipts)
    if draw:
        return
    votes, hashes = news_draw.readings(packets)
    data = encode(proposals, votes)
    results = compute(name, data, hashes)
    if write:
        same_or_new(table, data)
        same_or_new(report, canonical(results) + b"\n")
    check(public(name) == results, "Private and public format readings differ")
    print(name, {k: {v: r["both_yes"] for v, r in g.items()} for k, g in results["groups"].items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("domain", choices=("news", "review"))
    parser.add_argument("part", choices=format_trial.STUDIES)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--draw", action="store_true")
    run(**vars(parser.parse_args()))
