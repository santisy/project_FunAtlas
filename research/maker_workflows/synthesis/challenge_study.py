"""Collect scoped evidence, issue reviews and validate the original signed study design."""

import argparse
import asyncio
from pathlib import Path

from . import challenge_clients as edits
from . import challenge_judges as judges
from . import challenge_mcp as transport
from .challenge_plan import BASE, collect, originals
from .cohort import HERE, fingerprint, immutable, read, require
from .seal import digest
from .transfer import check
from .transfer_mcp import SOURCES
from .transfer_plan import BASE as PREVIOUS


def verify(freeze=False):
    check()
    files = [
        *sorted(HERE.glob("challenge*.py")),
        HERE / "challenge-plan.md",
        Path("src/funatlas/studio/design_challenge.py"),
    ]
    lock = dict(
        files={str(p): digest(p) for p in files},
        inherited=digest(PREVIOUS / "lock.json"),
        controls=digest(SOURCES),
        focus=fingerprint(collect()),
        originals=fingerprint(originals()),
    )
    path = BASE / "lock.json"
    if freeze:
        immutable(path, lock)
    require(read(path) == lock, "Protocol changed")
    print("Review seal", fingerprint(lock), flush=True)


def run(stage):
    verify(stage == "write")
    if stage == "write":
        print("Assigned", len(edits.distribute(asyncio.run(transport.run()))))
        return
    entries = edits.harvest()
    if stage == "read":
        asyncio.run(transport.confirm(entries))
        for folder, (_, _, ids) in judges.blind(entries).items():
            print(folder.parent.name, folder.name, len(ids))
    if stage == "score":
        require(len(read(BASE / "verified.json")) == 36, "Verify all references first")
        ratings = judges.readings(entries)
        from .audit import preference

        stats = preference(ratings)
        immutable(BASE / "preferences.json", stats)
        for key, pair in stats.items():
            print(key, len(pair["wins"]), len(pair["losses"]), pair["p"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("write", "read", "score"))
    run(parser.parse_args().stage)
