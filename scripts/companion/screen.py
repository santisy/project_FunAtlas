"""Reuse a checked screening decision only for the identical public release and policy."""

from __future__ import annotations

import argparse
import json
from hashlib import sha256
from pathlib import Path
from typing import TYPE_CHECKING, Any

from funatlas.studio.pack import Pack
from funatlas.studio.reader import no_duplicates

if TYPE_CHECKING:
    from .knowledge import Knowledge

ROOT = Path(__file__).resolve().parents[2]
FILE = Path(__file__).with_name("screen.json")
PIN = "ba370787b6ae40573ae57869d31ae144d5ab04deed4b3c4778f64c9102005975"
INPUTS = (
    "scripts/companion/reviewed.tsv",
    "scripts/companion/reviewed.py",
    "scripts/studio/field/release.py",
    "scripts/studio/field/selection.py",
    "research/data_recovery/news_inventory.py",
    "research/decision_evidence/transfer/corpus.py",
    "research/decision_evidence/transfer/full.py",
    "research/decision_evidence/formatting/privacy.py",
    "research/decision_evidence/evidence/integrity.json",
    "research/decision_evidence/evidence/connections.json",
    "research/decision_evidence/lab/linked.py",
    "research/decision_evidence/lab/library.py",
)


def identity(pack: Pack) -> dict[str, Any]:
    """Bind every argument to the screen, including the name paired with each statement."""
    rows = [
        [k, pack.apps[k], pack.listing(k).title, n.digest, n.span.sha256, n.statement, n.limit]
        for k, n in sorted(pack.notes.items())
    ]
    return {
        "release": pack.revision,
        "inputs": {k: sha256((ROOT / k).read_bytes()).hexdigest() for k in INPUTS},
        "rows": sha256(
            json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode()
        ).hexdigest(),
    }


def encode(knowledge: Knowledge, hosted: frozenset[str]) -> bytes:
    if knowledge.pack is not knowledge.base.pack or knowledge.hosted is not None:
        raise ValueError("Rebuild from an independent screening of the original edition.")
    active = knowledge.index.keys()
    reviewed = {k for k, r in knowledge.index.items() if r.admission == "local_review"}
    if not hosted <= active - reviewed:
        raise ValueError("Invalid hosted selection.")
    data = {
        "identity": identity(knowledge.pack),
        "edition": knowledge.revision,
        "withheld": sorted(knowledge.pack.notes.keys() - active),
        "reviewed": sorted(reviewed),
        "additional_local": sorted(active - reviewed - hosted),
    }
    return (json.dumps(data, indent=2) + "\n").encode()


def read(pack: Pack) -> dict[str, Any]:
    if FILE.is_symlink() or not FILE.is_file() or FILE.stat().st_size > 128_000:
        raise ValueError("Missing screening decisions.")
    raw = FILE.read_bytes()
    if sha256(raw).hexdigest() != PIN:
        raise ValueError("Screening decisions changed.")
    data = json.loads(raw, object_pairs_hook=no_duplicates)
    if not isinstance(data, dict) or data.get("identity") != identity(pack):
        raise ValueError("Recheck the screening for this edition and policy.")
    return data


def main() -> None:
    from contextlib import closing

    from .knowledge import rebuild
    from .search import Search

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--out", type=Path, help="Write a new candidate instead of verifying the release."
    )
    args = cli.parse_args()
    with closing(Search(rebuild())) as search:
        body = encode(search.k, search.public)
        if args.out:
            with args.out.open("xb") as out:
                out.write(body)
        elif sha256(body).hexdigest() != PIN or FILE.read_bytes() != body:
            raise ValueError("The saved decisions differ from a fresh review.")
        print(len(search.k.index), "references,", len(search.public), "eligible for hosted use")
        print(sha256(body).hexdigest())


if __name__ == "__main__":
    main()
