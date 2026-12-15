"""Metered hosted calls on the frozen public question set. Never start a gaming-agent turn."""

import argparse
import csv
from pathlib import Path

from funatlas.flash import Flash
from funatlas.studio.pack import load
from funatlas.studio.reader import critique, select

from .meter import SCALE, replayed, run, spent

QUERIES = Path("eval/v02/questions.tsv")


def ask(rows, ledger):
    pack = load()
    with Flash() as client:
        for row in rows:
            q = row["question"]

            def call(kind, body, name=row["id"]):
                return run(client, ledger, "advisory", f"advisor-{name}-{kind}", body)

            choice = select(pack, q, call)
            if choice and choice.study:
                critique(pack.studies[choice.study], q, call)
            print(row["id"], spent(replayed(ledger)) / SCALE, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--billable", required=True, action="store_true")
    p.add_argument("--ledger", type=Path, required=True)
    a = p.parse_args()
    with QUERIES.open() as f:
        ask(list(csv.DictReader(f, delimiter="\t")), a.ledger)
