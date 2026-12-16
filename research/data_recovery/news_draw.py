"""Reproduce historical change proposals and mask their provenance before paired reading."""

import argparse
from collections import Counter
from pathlib import Path

from research.label_recovery.panel import check, same_or_new

from . import expansion, news_changes, news_screen
from .claim_report import AUDITS, ratings
from .queue import file_hash
from .receipts import canonical, digest
from .restore import ROOT
from .run import save


def identifier(part, key):
    return digest(f"FunAtlas/dates/{part}/blind/{key}".encode())[:16]


def groups(part, candidates):
    """Draw on opaque identifiers. Published identifiers suffice to replay the ranking."""
    check(part in news_screen.COHORTS, "Unknown comparison")
    passes = [v for v, passed in candidates.items() if passed]
    held = [v for v, passed in candidates.items() if not passed]

    def rank(step, items):
        return sorted(
            items, key=lambda uid: (digest(f"FunAtlas/dates/{part}/{step}/{uid}".encode()), uid)
        )

    pilot = part == "pilot"
    chosen = (
        rank("candidate", passes)[: None if pilot else 200]
        + rank("control", held)[: 32 if pilot else 40]
    )
    shuffled = rank("mix", chosen)
    size = max(1, (len(chosen) + 239) // 240)
    return {f"news-{part}-{i + 1}": shuffled[i::size] for i in range(size) if shuffled[i::size]}


def seals(part):
    return dict(
        code=file_hash(Path(__file__)),
        plan=file_hash(news_screen.PLAN),
        screen=file_hash(expansion.PUBLIC / f"news-screen-{part}.json"),
        proposals=file_hash(expansion.PUBLIC / f"news-changes-{part}.json"),
    )


def prepare(part, fragments, results):
    samples = {}
    passed = {}
    seen = set()
    for x, r in zip(fragments, results, strict=True):
        uid = identifier(part, x.key)
        check(x.key == r["key"] and uid not in seen, "Unpaired or repeated changes")
        seen.add(uid)
        if "proposal" not in r:
            check(r["outcome"] != "supported", "Approved without proposal")
            continue
        proposal = news_changes.Change.model_validate(r["proposal"])
        samples[uid] = dict(id=uid, **news_changes.message(x), proposal=proposal.model_dump())
        passed[uid] = r["outcome"] == "supported"
    packets = groups(part, passed)
    check(packets, "No proposals for review")
    return {name: [samples[uid] for uid in ids] for name, ids in packets.items()}, passed


def draw(part, fragments, results, *, write=False):
    packets, passed = prepare(part, fragments, results)
    exports = {}
    for name, packet in packets.items():
        path = ROOT / "audit" / name / "packet.jsonl"
        check(write or path.is_file(), "Missing packet")
        save(path, packet)
        exports[name] = dict(packet=file_hash(path), count=len(packet))
    sample = [row["id"] for packet in packets.values() for row in packet]
    report = dict(
        part=part,
        exports=exports,
        population=len(passed),
        supported=sum(passed.values()),
        draw=Counter("candidate" if passed[uid] else "control" for uid in sample),
        **seals(part),
    )
    path = AUDITS / f"news-{part}-draw.json"
    raw = canonical(report) + b"\n"
    if write:
        same_or_new(path, raw)
    check(path.read_bytes() == raw, "Draw does not match protocol")
    print(exports)
    return packets, passed


def readings(packets):
    votes = {}
    hashes = {}
    for name, packet in packets.items():
        ids = [r["id"] for r in packet]
        folder = ROOT / "audit" / name
        readers = []
        for person in ("a", "b"):
            path = folder / f"{person}.tsv"
            check(path.is_file() and not path.is_symlink(), "Missing reader")
            body = path.read_bytes()
            hashes[f"{name}-{person}"] = digest(body)
            report = ratings(body, ids)
            check(list(report) == ids, "Rating order changed")
            readers.append(report)
        for uid in ids:
            check(uid not in votes, "Duplicate grade")
            votes[uid] = tuple(reader[uid] for reader in readers)
    return votes, hashes


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("part", choices=news_screen.COHORTS)
    cli.add_argument("--write", action="store_true")
    options = cli.parse_args()
    _, fragments, results = news_changes.run(options.part)
    draw(options.part, fragments, results, write=options.write)
