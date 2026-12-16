"""Freeze treatment code and expose only maker-visible fields to generation."""

import argparse
import csv
import io
import secrets
from collections import Counter
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

from funatlas.studio.design_evidence import GENRES
from scripts.studio.first_turn.protocol import TASK

from .editions import HERE
from .meter import exclusive, read

PRIVATE = Path(".cache/v05/blind")
RUN = Path(".cache/v05/prospective")
REPORT = HERE / "prospective"
LOCK = HERE / "methods.json"

SHARED = [
    "protocol.md",
    "meter.py",
    "panels.py",
    "holdout.py",
    "methods.md",
    "registration.json",
    "editions.py",
    "index_trial.py",
    "discover.py",
    "propose.py",
    "compare_accounts.py",
    "prospective.py",
    "design_trial.py",
]
CORE = [
    "account_answer",
    "account_terms",
    "account_rank",
    "arithmetic",
    "controlled_design",
    "design_dialogue",
    "engine",
    "design_evidence",
    "service",
    "source_answer",
    "source_review",
    "consultation",
    "discovery",
    "replay_guard",
    "updates",
    "fieldwork",
    "retrieval",
    "design_model",
    "design_mcp",
    "evidence_requests",
]
FIELD = [
    "passage_index",
    "account_fidelity",
    "account_candidate",
    "account_admission",
    "account_leads",
    "account_discovery",
    "annotation",
    "selection",
    "admission",
    "vocabulary",
]


def fixed():
    registry = read(HERE / "registration.json")
    files = [
        *(Path("research/evidence_loop") / name for name in SHARED),
        *(Path("src/funatlas/studio") / (name + ".py") for name in CORE),
        *(Path("scripts/studio/field") / (name + ".py") for name in FIELD),
        Path("scripts/studio/first_turn/protocol.py"),
        Path("src/funatlas/flash.py"),
    ]
    hashes = {str(f): sha256(f.read_bytes()).hexdigest() for f in files}
    for f in ["protocol.md", "meter.py"]:
        if registry["files"][f] != hashes["research/evidence_loop/" + f]:
            raise ValueError("Registration changed")
    return {
        "sha256": hashes,
        "task": TASK,
        "blind": {f: registry["files"][f] for f in ("maker.tsv", "rules.tsv")},
    }


def validate():
    lock = read(LOCK)
    if lock["files"] != fixed():
        raise ValueError("Frozen implementation changed")
    return lock


def stamp():
    hashes = fixed()
    if LOCK.exists():
        raise ValueError("Already locked")
    for name, digest in hashes["blind"].items():
        if sha256((PRIVATE / name).read_bytes()).hexdigest() != digest:
            raise ValueError("Source digest drift")
    idx = sha256(Path(".cache/v05/passages/manifest.json").read_bytes()).hexdigest()
    exclusive(
        LOCK,
        {
            "utc": datetime.now(UTC).isoformat(),
            "files": hashes,
            "index": idx,
            "seed": secrets.token_hex(32),
        },
    )
    print("Locked", sha256(LOCK.read_bytes()).hexdigest())


def sample(group, *, public=False, evaluation=False):
    lock = validate()
    name = group + ".tsv"
    raw = ((REPORT if public else PRIVATE) / name).read_bytes()
    if sha256(raw).hexdigest() != lock["files"]["blind"][name]:
        raise ValueError("Changed author text")
    rows = list(csv.DictReader(io.StringIO(raw.decode()), delimiter="\t"))
    prefix, quota = {"rules": ("j", 3), "maker": ("h", 5)}[group]
    keep = ["id", "genre", "question", *(["brief"] if group == "rules" else [])]
    if (
        len(rows) != 6 * quota
        or Counter(r["genre"] for r in rows) != {g: quota for g in GENRES}
        or [r["id"] for r in rows] != [f"{prefix}{i + 1:02}" for i in range(len(rows))]
        or len({r["question"] for r in rows}) != len(rows)
        or any(set(r) != {*keep, "scope", "criterion"} or not all(r.values()) for r in rows)
    ):
        raise ValueError("Unexpected author packet")
    if evaluation:
        return rows
    return [{k: r[k] for k in keep} for r in rows]


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--freeze", action="store_true")
    args = cli.parse_args()
    if args.freeze:
        stamp()
    else:
        print("Verified", validate()["utc"])
