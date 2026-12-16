"""Read private Sky Post receipts locally and keep randomized labels separate from tool access."""

import argparse
import json
import os
import re
import sqlite3
import stat
from contextlib import closing
from pathlib import Path

from funatlas.studio.reader import no_duplicates

from ..arena_feedback import DATABASE, from_export
from ..host import verify

OUTCOMES = ("with_funatlas", "without_funatlas", "tie", "neither")


def empty():
    return {label: 0 for label in OUTCOMES}


def read_inbox(database: Path, catalog: dict, receipt: str | None = None):
    """Use only builds verified from the archived pair, never client-supplied tool counts."""
    if receipt and not re.fullmatch("[a-f0-9]{16}", receipt):
        raise ValueError("Expected an online receipt")
    for path, valid in [(database.parent, stat.S_ISDIR), (database, stat.S_ISREG)]:
        info = path.lstat()
        verify(
            valid(info.st_mode) and info.st_uid == os.geteuid() and not info.st_mode & 0o077,
            "Choose a private inbox owned by this account",
        )
    studies = {}
    for pair, meta in catalog.items():
        verify(
            len(meta) == 2
            and {b["funatlas"] for b in meta} == {False, True}
            and meta[0]["sha256"] != meta[1]["sha256"],
            "Ambiguous build assignment",
        )
        studies[pair] = {
            "experiment": meta[0]["experiment"],
            "ballots": 0,
            "outcomes": empty(),
            "funatlas_shown_as": {"A": empty(), "B": empty()},
            "choices_by_label": {"A": 0, "B": 0, "tie": 0, "neither": 0},
            "with_notes": 0,
        }

    sql = "SELECT result FROM votes"
    params = ()
    if receipt:
        sql += " WHERE receipt = ?"
        params = (receipt,)
    with closing(sqlite3.connect(database.absolute().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("PRAGMA query_only = ON")
        db.execute("PRAGMA trusted_schema = OFF")
        for (raw,) in db.execute(sql, params):
            try:
                result = json.loads(raw, object_pairs_hook=no_duplicates)
                pair = result["pair"]
                if pair not in catalog:
                    continue
                ballot = from_export(result, catalog)
            except (ValueError, KeyError, TypeError, IndexError):
                raise ValueError("Invalid stored ballot. Check the private inbox.") from None
            assigned = "A" if catalog[pair][ballot.assignment]["funatlas"] else "B"
            choice = ballot.choice
            outcome = choice
            if choice in ("A", "B"):
                outcome = "with_funatlas" if assigned == choice else "without_funatlas"
            if receipt:
                return {
                    "experiment": studies[pair]["experiment"],
                    "pair": pair,
                    "funatlas_label": assigned,
                    "choice": choice,
                    "outcome": outcome,
                    "note": ballot.notes,
                }
            summary = studies[pair]
            summary["ballots"] += 1
            summary["outcomes"][outcome] += 1
            summary["funatlas_shown_as"][assigned][outcome] += 1
            summary["choices_by_label"][choice] += 1
            summary["with_notes"] += bool(ballot.notes.strip())
    if receipt:
        raise ValueError("No matching receipt for these builds")
    return {
        "unit": "Saved ballots. People can submit more than once. Counts do not measure a causal effect.",
        "pairs": studies,
    }


def main():
    from .site import verified_studies

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=DATABASE)
    parser.add_argument(
        "--note", metavar="RECEIPT", help="Show the private comment for one receipt"
    )
    args = parser.parse_args()
    catalog = {s["id"]: [side["meta"] for side in s["sides"]] for s in verified_studies()}
    print(json.dumps(read_inbox(args.database, catalog, args.note), indent=2))


if __name__ == "__main__":
    main()
