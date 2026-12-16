"""Mask and replay a pooled reading of candidates for unnamed design questions."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

from funatlas.studio.discovery import cite
from funatlas.studio.fieldwork import expanded_pack

from ..isolation import ROOT
from .audit import require, tsv
from .precision_sample import file_hash
from .questions import SCOPES
from .replay import read

PLAN = "c2ffc54eb33baf55f6e4b92da6c986442988381f72deadff278f995bef3b9f92"
DIALOGUE = ROOT / "eval/v04/dialogue"
FOLDER = DIALOGUE.with_name("usefulness")
ARMS = ("legacy", "scoped")
GRADES = ("direct", "partial", "unrelated")
DEPTH = 5


def select(questions, rows):
    require(len(questions) == len(rows) == 72, "Expected all 72 questions")
    pool = {}
    for i, (item, result) in enumerate(zip(questions, rows, strict=True)):
        qid = item["id"]
        require(
            qid == result["id"] == f"q{i + 1:02d}" and item["key"] == result["target"],
            "Wrong question or target",
        )
        if SCOPES[i % len(SCOPES)] != "implicit":
            continue
        require(
            not item["history"] and item["question"].strip(), "Unexpected history or blank question"
        )
        lists = {arm: result["rankings"][arm][:DEPTH] for arm in ARMS}
        require(all(len(keys) == len(set(keys)) for keys in lists.values()), "Duplicate candidate")
        pool[qid] = lists
    require(len(pool) == 12, "Changed unnamed subset")
    return pool


def mask(pool):
    pairs = {(q, k) for q, lists in pool.items() for keys in lists.values() for k in keys}

    def order(pair):
        return sha256(("funatlas-usefulness-1/" + "/".join(pair)).encode()).digest(), pair

    return {pair: f"r{i:03}" for i, pair in enumerate(sorted(pairs, key=order), 1)}


def presentation(pack, questions, labels):
    out = []
    for (qid, key), label in labels.items():
        claim = cite(pack, key)
        channel = pack.sources[pack.notes[key].source].channel if key in pack.notes else "store"
        out.append(
            dict(
                id=label,
                question=questions[qid]["question"],
                channel=channel,
                kind=claim.kind,
                statement=claim.statement,
                limit=claim.limit,
            )
        )
    return "".join(json.dumps(item) + "\n" for item in out).encode()


def grades(path, labels):
    rows = list(tsv(path))
    require(
        [r["id"] for r in rows] == list(labels.values())
        and all(
            tuple(r) == ("id", "mark", "reason")
            and r["mark"] in GRADES
            and 16 <= len(r["reason"].strip()) <= 300
            for r in rows
        ),
        "Incomplete or malformed reading",
    )
    return {r["id"]: r["mark"] for r in rows}


def results(pool, questions, labels, marks):
    cases = []
    for q, lists in pool.items():
        case = {"id": q}
        for arm, keys in lists.items():
            ids = [labels[q, key] for key in keys]
            ratings = [marks[i] for i in ids]
            case[arm] = dict(
                labels=ids,
                exact=questions[q]["key"] in keys,
                direct=ratings.count("direct"),
                partial=ratings.count("partial"),
            )
        cases.append(case)
    measures = {}
    for arm, other in (ARMS, ARMS[::-1]):
        assessed = [case[arm] for case in cases]
        misses = [row for row in assessed if not row["exact"]]
        measures[arm] = dict(
            questions=len(cases),
            with_direct=sum(bool(row["direct"]) for row in assessed),
            only_arm_with_direct=sum(
                bool(case[arm]["direct"]) and not case[other]["direct"] for case in cases
            ),
            slots=DEPTH * len(cases),
            empty=sum(DEPTH - len(row["labels"]) for row in assessed),
            direct=sum(row["direct"] for row in assessed),
            partial=sum(row["partial"] for row in assessed),
            target_misses=len(misses),
            misses_with_direct=sum(bool(row["direct"]) for row in misses),
        )
    return dict(measures=measures, cases=cases)


def save(path, data):
    with path.open("x") as out:
        print(json.dumps(data, indent=2), file=out)


def audit(*, prepare=None, rankings=None, score=False):
    seal = FOLDER / "seal.json"
    if prepare:
        require(
            not FOLDER.exists()
            and not prepare.exists()
            and rankings
            and rankings.resolve().parent == DIALOGUE.resolve(),
            "Expected fresh paths and dialogue rankings",
        )
    else:
        name = read(seal)["rankings"]
        require(name == Path(name).name, "Invalid filename")
        rankings = DIALOGUE / name
    source = DIALOGUE / "collection.tsv"
    lock = read(DIALOGUE / "collection-lock.json")
    require(
        file_hash(ROOT / "docs/v04/usefulness-plan.md") == PLAN
        and file_hash(source) == lock["sha256"],
        "Changed plan or questions",
    )
    pack = expanded_pack()
    require(lock["dataset"] == pack.revision, "Changed dataset")
    items = list(tsv(source))
    run = read(rankings)
    require(run["sources"] == {"holdout": lock["sha256"]}, "Rankings belong to another study")
    pool = select(items, run["rows"])
    questions = {item["id"]: item for item in items}
    labels = mask(pool)
    masked = presentation(pack, questions, labels)
    registration = dict(
        plan=PLAN,
        questions_sha256=file_hash(source),
        dataset=pack.revision,
        rankings=rankings.name,
        rankings_sha256=file_hash(rankings),
        pooled=len(labels),
        masked_sha256=sha256(masked).hexdigest(),
    )
    if prepare:
        FOLDER.mkdir()
        prepare.mkdir(parents=True, mode=0o700)
        (prepare / "panels.jsonl").write_bytes(masked)
        save(seal, registration)
        return registration
    require(read(seal) == registration, "Masked reading input changed")
    path = FOLDER / "judgments.tsv"
    summary = dict(
        judgments_sha256=file_hash(path), **results(pool, questions, labels, grades(path, labels))
    )
    output = FOLDER / "summary.json"
    if score:
        save(output, summary)
    require(read(output) == summary, "Changed reading results")
    return summary["measures"]


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--prepare", type=Path)
    mode.add_argument("--score", action="store_true")
    cli.add_argument("--rankings", type=Path)
    args = cli.parse_args()
    if bool(args.prepare) != bool(args.rankings):
        cli.error("--prepare and --rankings go together")
    print(json.dumps(audit(**vars(args)), indent=2))
