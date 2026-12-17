"""Commit a new random seed before using it. No model credentials and no endpoint writes."""

from __future__ import annotations

import argparse
import asyncio
import os
from pathlib import Path

from research.maker_workflows.architecture import commit
from research.maker_workflows.architecture.common import (
    check,
    digest,
    fingerprint,
    read,
    save,
    save_bytes,
)

from . import assessment, handoff, layout
from .relay import HOME, LAB

HERE = Path("research/maker_workflows/maker_lab")
LOCK = HOME / "lock.json"
PARENT = Path("research/maker_workflows")
APP = Path("src/funatlas/studio")


def material():
    files = [
        HERE / name
        for name in (
            "__init__.py",
            "games.py",
            "criteria.py",
            "play.py",
            "access.py",
            "assessment.py",
            "briefs.py",
            "handoff.py",
            "layout.py",
            "relay.py",
            "desk",
            "registration.py",
            "protocol.md",
        )
    ]
    files += [
        PARENT / "interaction/list_check.py",
        PARENT / "engine/agent_cases.py",
        Path("tests/studio/test_maker_lab.py"),
    ]
    files += [
        APP / (name + ".py")
        for name in (
            "decision_changes",
            "bounded_choice",
            "action_tradeoffs",
            "investigation_service",
            "investigation_mcp",
            "project_mcp",
            "project_notes",
            "project_state",
            "reading_list",
            "player_filters",
            "token_search",
            "token_vectors",
        )
    ]
    return dict(main=commit.verify(), materials={str(f): fingerprint(f) for f in files})


def verify():
    data = read(LOCK)
    check(data["plan"] == material(), "Change in maker test")
    return digest(data)


def seal():
    check(
        not (HOME / "projects.json").exists() and not (HOME / "tables").exists(),
        "Scheduling started",
    )
    if not LOCK.exists():
        save(LOCK, dict(plan=material(), randomness=os.urandom(32).hex()))
    key = verify()
    for name, h in read(LOCK)["plan"]["materials"].items():
        f = LAB / "committed" / key / name
        save_bytes(f, Path(name).read_bytes())
        check(fingerprint(f) == h, "Snapshot failure")
    print("Maker assignments commitment", key, flush=True)


def check_issued(seed):
    layout.schedule(seed, range(layout.BLOCKS), HOME)
    names = ["projects.json", "sequence.json"] + [f"tables/{i}.json" for i in range(layout.BLOCKS)]
    pins = {k: fingerprint(HOME / k) for k in names}
    save(HOME / "handoff.json", pins)
    print("No changed inputs", digest(pins))


def run(stage):
    if stage == "seal":
        return seal()
    seed = verify()
    if stage == "prepare":
        asyncio.run(layout.snapshots(seed, range(layout.BLOCKS), HOME / "tables"))
        verify()
    elif stage == "repeat":
        asyncio.run(layout.snapshots(seed, reversed(range(layout.BLOCKS)), HOME / "tables"))
        verify()
        check_issued(seed)
    elif stage in ("judge", "score"):
        check((HOME / "handoff.json").exists(), "Unverified material")
        check_issued(seed)
        handoff.judges(seed)
        if stage == "score":
            handoff.read_grades()
            assessment.report(seed)
    else:
        print("Verified", seed)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=("seal", "check", "prepare", "repeat", "judge", "score"))
    run(p.parse_args().command)
