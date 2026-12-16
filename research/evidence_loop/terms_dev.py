"""Create a private cache of query terms for the earlier maker questions."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from funatlas.flash import Flash
from funatlas.studio.account_terms import decompose
from research.maker_questions.run import questions

from .meter import StudyMeter, Tape, exclusive, read

ROOT = Path(".cache/v05/dev/accounts")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    live = StudyMeter(Flash()) if args.live else None

    def process(row):
        folder = ROOT / row["id"]
        tap = Tape(folder / "terms", "dev", live)
        terms = decompose(tap, [], row["question"]).model_dump()
        tap.complete()
        target = folder / "terms.json"
        if args.live and not target.exists():
            exclusive(target, terms)
        if read(target) != terms:
            raise ValueError("Facet drift")
        print(row["id"], len(tap.calls), tap.cost / 1e8)
        return tap.cost

    with ThreadPoolExecutor(max_workers=2) as workers:
        print("Total", sum(workers.map(process, questions())) / 1e8)


if __name__ == "__main__":
    main()
