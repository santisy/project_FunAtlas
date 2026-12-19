"""Keep incomplete vote receipts visible without changing any previously issued request."""

import argparse
import json
import sqlite3
from contextlib import closing

from funatlas.studio.design_model import METER

from .meter import HERE, PREFIX, WORK, save


def reconcile():
    root = WORK / "study-requests"
    states = []
    with closing(sqlite3.connect(METER.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        for row in sorted(root.glob("judge-*/*/00.pending")):
            p = json.loads(row.read_bytes())
            pin = row.parent.name
            receipts = db.execute(
                "SELECT utc,amount,finish FROM requests WHERE stage=? AND digest=?",
                (PREFIX + p["label"], p["input_sha256"]),
            ).fetchall()
            if (
                row.with_name("00.json").exists()
                or len(receipts) > 1
                or any(r[2] is not None for r in receipts)
            ):
                raise ValueError("Reconcile completed or ambiguous receipts separately.")
            states.append(
                dict(
                    request=p["input_sha256"],
                    stage=row.parent.parent.name,
                    tape=pin,
                    utc=receipts[0][0] if receipts else None,
                    reserved_units=receipts[0][1] if receipts else 0,
                    reason="interrupted before a complete reply",
                )
            )
    return states


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--apply", action="store_true")
    args = p.parse_args()
    states = reconcile()
    print("Incomplete", len(states), "reserved", sum(r["reserved_units"] for r in states))
    if args.apply:
        save(HERE / "interrupted.json", states)
        for r in states:
            save(WORK / "study-requests" / r["stage"] / (r["tape"] + ".failed"), r)


if __name__ == "__main__":
    main()
