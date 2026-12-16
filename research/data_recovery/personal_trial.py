"""Freeze and replay a complete range of previously unassigned first-person passages."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from itertools import batched
from pathlib import Path

from research.label_recovery.panel import check
from scripts.studio.field.decision_ledger import Ledger

from . import (
    cards,
    episode_revision,
    expansion,
    format_trial,
    index_report,
    inventory,
    personal_reader,
    player_action,
    review_census,
    transport,
    verified_account,
    work,
)
from .claim_report import AUDITS
from .decision_pass import PRIVATE
from .queue import file_hash
from .receipts import canonical, digest, session
from .restore import ROOT
from .run import read_lines, save

PLAN = Path(__file__).with_name("personal-plan.md")
RUBRIC = PLAN.parent / "rubrics/personal.md"
TAGS = ("linked-cue", "person")
WAVES = tuple(expansion.SEGMENTS)
FIRST = WAVES[0]


def paths(wave):
    check(wave in WAVES, "Invalid source range")
    return tuple(
        AUDITS / f"personal-{wave}-{suffix}"
        for suffix in (
            "inputs.json",
            "summary.json",
            "proposals.tsv",
            "packets.json",
            "votes.tsv",
            "audit.json",
        )
    )


def protocol(wave):
    paths(wave)
    proof = dict(
        wave=wave,
        plan=file_hash(PLAN),
        rubric=file_hash(RUBRIC),
        frame=file_hash(expansion.PUBLIC / (wave + ".json")),
        excluded=file_hash(player_action.SEAL),
        code={
            m.__name__.split(".")[-1]: file_hash(Path(m.__file__))
            for m in (
                cards,
                episode_revision,
                expansion,
                inventory,
                personal_reader,
                player_action,
                verified_account,
            )
        },
        workflow=file_hash(Path(__file__)),
        writer=digest(personal_reader.WRITER.encode()),
        verifier=digest(personal_reader.VERIFY.encode()),
    )
    if wave != FIRST:
        from .personal_audit import public

        previous = public(FIRST)
        check(
            previous["full"] >= 12, "The first action study did not meet its feasibility threshold"
        )
        proof["qualification"] = digest(canonical(previous))
    return proof


def diagnostic():
    previous = index_report.read_json(player_action.SEAL)
    check(
        previous["code"] == file_hash(Path(player_action.__file__))
        and previous["frame"] == file_hash(expansion.PUBLIC / "coverage.json")
        and set(previous["packets"]) == {"player-action-1", "player-action-2"},
        "Changed source diagnostic",
    )
    masked = set()
    for name, proof in previous["packets"].items():
        path = ROOT / "audit" / name / "packet.jsonl"
        work.check_file(path)
        check(
            proof["count"] == 216 and file_hash(path) == proof["sha256"],
            "Missing source diagnostic",
        )
        masked.update(r["id"] for r in read_lines(path))
    check(len(masked) == 432, "Overlapping diagnostic packets")
    return masked


def select(refs, masked, resolve=inventory.resolve):
    selected = []
    removed = Counter()
    seen = set()
    for ref in refs:
        check(
            ref["cohort"] == "candidate"
            and ref["pool"] in ("fresh", "extension", "older")
            and ref["route"] == "retain"
            and ref["language"] in ("english", "schinese"),
            "Unexpected retained passage",
        )
        if player_action.rank("mask", ref["document"])[:16] in masked:
            removed["diagnostic"] += 1
            continue
        tag = player_action.stratum(resolve(ref)["passage"])
        if tag not in TAGS:
            removed["other"] += 1
            continue
        check(ref["span"] not in seen, "Repeated passage")
        seen.add(ref["span"])
        selected.append((tag, ref))
    return selected, removed


def frame(wave, *, write=False):
    proof = protocol(wave)
    retained = player_action.partition(wave)["retained"]
    selected, removed = select(retained, diagnostic())
    counts = Counter(tag for tag, _ in selected)
    check(
        removed["diagnostic"] == (216 if wave == FIRST else 0)
        and (wave != FIRST or counts == {"linked-cue": 5366, "person": 2992}),
        "Unexpected source diagnostic overlap or population",
    )
    ledger = Ledger()
    tasks = [(verified_account.read_screened(ledger, ref), tag, ref) for tag, ref in selected]
    proof.update(
        retained=expansion.stats(retained),
        removed=dict(removed),
        selected=expansion.stats([ref for _, ref in selected]),
        strata=dict(counts),
    )
    review_census.freeze(paths(wave)[0], canonical(proof) + b"\n", write)
    return tasks


def extract(wave, *, live=False, workers=8):
    seal, summary, *_ = paths(wave)
    tasks = frame(wave, write=live)
    results = []
    outcomes = Counter()
    with session(live) as db, ThreadPoolExecutor(max_workers=workers) as pool:
        cache = transport.ReservedFlash(db)
        for batch in batched(tasks, 512):
            rows = list(pool.map(lambda t: personal_reader.read(cache, t[0]), batch))
            results.extend(rows)
            outcomes.update(r["outcome"] for r in rows)
            print(wave, len(results), len(tasks), dict(outcomes), flush=True)
    path = PRIVATE / f"personal-{wave}.jsonl"
    work.check_file(path)
    check(live or path.is_file(), "Missing private reader output")
    save(path, results)
    groups = {
        tag: dict(
            Counter(r["outcome"] for (_, t, _), r in zip(tasks, results, strict=True) if t == tag)
        )
        for tag in TAGS
    }
    stats = dict(
        seal=file_hash(seal),
        output=file_hash(path),
        count=len(tasks),
        outcomes=dict(outcomes),
        strata=groups,
        incremental=format_trial.cost(db, results),
    )
    review_census.freeze(summary, canonical(stats) + b"\n", live)
    print(wave, stats["incremental"]["estimate"])
    return tasks, results


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("wave", choices=WAVES)
    cli.add_argument("--workers", type=int, choices=range(1, 41), default=8)
    cli.add_argument("--live", action="store_true")
    extract(**vars(cli.parse_args()))
