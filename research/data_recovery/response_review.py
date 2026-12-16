"""Separate a concrete response to gameplay from a progress report or technical problem."""

import argparse
import collections
import csv
import io
import re
from pathlib import Path

from research.label_recovery.panel import check

from . import (
    audit_table,
    index_report,
    link_audit,
    personal_audit,
    personal_trial,
    public_audit,
    review_census,
    work,
)
from .claim_report import AUDITS
from .queue import file_hash
from .receipts import canonical, digest
from .restore import ROOT
from .run import read_lines, save

PLAN = Path(__file__).with_name("response-plan.md")
RUBRIC = PLAN.parent / "rubrics/response.md"
CLASSES = {"unclear", "technical", "progress", "response", "context"}
VOTES = ("id", "a", "b")


def paths(wave):
    personal_trial.paths(wave)
    return tuple(
        AUDITS / f"response-{wave}-{tag}" for tag in ("draw.json", "votes.tsv", "audit.json")
    )


def rank(wave, label, uid):
    return digest(f"FunAtlas/response/v1/{wave}/{label}/{uid}".encode())


def deal(wave, approved, positives):
    check(positives <= approved, "Unknown full endorsement")
    rejected = sorted(approved - positives, key=lambda u: rank(wave, "control", u))
    include = positives | set(rejected[: len(positives) // 4])
    masks = {rank(wave, "mask", uid)[:16]: uid for uid in sorted(include)}
    check(len(masks) == len(include), "Repeated response identity")
    ids = sorted(masks, key=lambda u: rank(wave, "deal", u))
    n = (len(ids) + 199) // 200
    return masks, {f"response-{wave}-{i + 1}": ids[i::n] for i in range(n)}


def frame(wave):
    info, positive = personal_audit.verified(wave)
    _, _, table, draw, _, summary = personal_trial.paths(wave)
    proof = index_report.read_json(draw)
    rows = public_audit.table(table, proof["proposals"], personal_audit.HEAD)
    approved = {uid for uid, r in rows.items() if r["verdict"] == "supported"}
    check(
        len(approved) == info["approved"] and len(positive) == info["full"],
        "Changed initial approvals",
    )
    masks, panels = deal(wave, approved, set(positive))
    protocol = dict(
        wave=wave,
        study=file_hash(summary),
        method=file_hash(Path(__file__)),
        plan=file_hash(PLAN),
        rubric=file_hash(RUBRIC),
        positions=digest(canonical(panels)),
        masked=digest(canonical(masks)),
    )
    return protocol, proof["packets"], positive, masks, panels


def prepare(wave, *, write=False):
    protocol, original, _, masks, panels = frame(wave)
    cases = {}
    for name, seal in original.items():
        path = ROOT / "audit" / name / "packet.jsonl"
        work.check_file(path)
        check(file_hash(path) == seal["sha256"], "Different original reading")
        for record in read_lines(path):
            uid = record.pop("id")
            check(
                uid not in cases
                and set(record)
                == {"passage", "topic", "statement", "mechanic", "condition", "response"},
                "Unmasked or repeated proposal",
            )
            cases[uid] = record
    check(set(masks.values()) <= cases.keys(), "Missing proposal")
    meta = {}
    for name, ids in panels.items():
        path = ROOT / "audit" / name / "packet.jsonl"
        work.check_file(path)
        check(write or path.is_file(), "Missing response packet")
        save(path, [dict(id=u, **cases[masks[u]]) for u in ids])
        meta[name] = dict(count=len(ids), sha256=file_hash(path))
    review_census.freeze(paths(wave)[0], canonical(dict(protocol, packets=meta)) + b"\n", write)
    return panels


def grades(raw, ids):
    reader = csv.DictReader(io.StringIO(raw.decode()), delimiter="\t", strict=True)
    check(reader.fieldnames == ["id", "class", "reason"], "Wrong response rating header")
    rows = {}
    for row in reader:
        check(
            None not in row
            and row["id"] not in rows
            and row["class"] in CLASSES
            and row["reason"]
            and "\n" not in row["reason"]
            and "\r" not in row["reason"],
            "Repeated or malformed response reading",
        )
        rows[row["id"]] = row["class"]
    check(list(rows) == ids, "Missing or unordered response vote")
    return rows


def encode(votes):
    lines = ["\t".join(VOTES), *["\t".join((k, *votes[k])) for k in sorted(votes)]]
    return ("\n".join(lines) + "\n").encode("ascii")


def readings(panels):
    values, readers = {}, {}
    for name, ids in panels.items():
        sides = []
        for side in ("a", "b"):
            path = ROOT / "audit" / name / (side + ".tsv")
            work.check_file(path)
            check(path.is_file() and path.stat().st_nlink == 1, "Missing or linked response vote")
            raw = path.read_bytes()
            sides.append(grades(raw, ids))
            readers[name + "-" + side] = digest(raw)
        for key in ids:
            check(key not in values, "Repeated vote")
            values[key] = (sides[0][key], sides[1][key])
    return encode(values), readers


def compare(keys, votes):
    pairs = [votes[k] for k in keys]
    counts = collections.Counter(a if a == b else "split" for a, b in pairs)
    return dict(
        n=len(keys),
        both={c: counts[c] for c in sorted(CLASSES)},
        split=counts["split"],
        split_response=sum((a == "response") != (b == "response") for a, b in pairs),
        interval=audit_table.interval(counts["response"], len(keys)) if keys else None,
    )


def assess(wave, raw, readers):
    protocol, _, positive, masks, panels = frame(wave)
    path = paths(wave)[0]
    draw = index_report.read_json(path)
    meta = draw.pop("packets")
    check(
        canonical(draw) == canonical(protocol)
        and meta.keys() == panels.keys()
        and all(
            p.keys() == {"count", "sha256"}
            and p["count"] == len(panels[k])
            and link_audit.sha(p["sha256"])
            for k, p in meta.items()
        )
        and readers.keys() == {name + "-" + s for name in panels for s in ("a", "b")}
        and all(map(link_audit.sha, readers.values())),
        "Different response procedure or readers",
    )
    table = public_audit.parse_table(raw, VOTES)
    votes = {k: (r["a"], r["b"]) for k, r in table.items()}
    check(
        votes.keys() == masks.keys()
        and all(
            re.fullmatch("[0-9a-f]{16}", k) and a in CLASSES and b in CLASSES
            for k, (a, b) in votes.items()
        )
        and raw == encode(votes),
        "Incomplete response vote pairs",
    )
    main = {k for k, u in masks.items() if u in positive}
    selected = {
        u: positive[u]
        for k, u in masks.items()
        if k in main and votes[k] == ("response", "response")
    }
    check(len(main) == len(positive), "Missing initial endorsement")
    result = dict(
        wave=wave,
        draw=file_hash(path),
        readers=readers,
        ratings=digest(raw),
        candidates=compare(main, votes),
        controls=compare(votes.keys() - main, votes),
        eligible=len(selected),
    )
    return result, selected


def public(wave):
    _, ratings, report = paths(wave)
    meta = index_report.read_json(report)
    expected, selected = assess(wave, ratings.read_bytes(), meta["readers"])
    check(
        not ratings.is_symlink() and canonical(meta) == canonical(expected),
        "Changed response audit",
    )
    return expected, selected


def run(wave, *, write=False, packets=False):
    panels = prepare(wave, write=write and packets)
    if packets:
        print(wave, {name: len(ids) for name, ids in panels.items()})
        return
    _, ratings, report = paths(wave)
    raw, readers = readings(panels)
    info, _ = assess(wave, raw, readers)
    review_census.freeze(ratings, raw, write)
    review_census.freeze(report, canonical(info) + b"\n", write)
    print(public(wave)[0]["candidates"], info["controls"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("wave", choices=personal_trial.WAVES)
    cli.add_argument("--write", action="store_true")
    cli.add_argument("--packets", action="store_true")
    run(**vars(cli.parse_args()))
