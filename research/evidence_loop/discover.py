"""Develop with old queries. Persist private locator data rather than duplicate review text."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path

from funatlas.flash import Flash
from funatlas.studio.account_terms import Facets
from funatlas.studio.service import select_pack
from research.maker_questions.run import questions
from scripts.studio.field.account_discovery import candidates, decide
from scripts.studio.field.passage_index import _hit

from .meter import StudyMeter, Tape, exclusive, read
from .terms_dev import ROOT

INDEX = Path(".cache/v05/passages")
ARCHIVE = Path(".cache/v04")


def location(item):
    hit = _hit(
        int(item.source.game[1:]),
        item.source.language,
        item.text,
        item.source.sha256,
        item.span.start,
    )
    data = asdict(hit)
    del data["text"]
    return data


def survey(pack, path, scope, live, row, terms):
    entries, flow = candidates(pack, INDEX, ARCHIVE, row["genre"], terms)
    tap = Tape(path / "triage", scope, live)
    keep, results = decide(tap, row["question"], entries)
    tap.complete()
    report = {**flow, **results, "pool": [location(item) for item in entries], "keep": keep}
    target = path / "leads.json"
    if live and not target.exists():
        exclusive(target, report)
    if read(target) != report:
        raise ValueError("Lead selection drift")
    print(row["id"], len(entries), len(keep), len(tap.calls), tap.cost / 1e8)
    return [entries[i] for i in keep]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    live = StudyMeter(Flash()) if args.live else None
    pack = select_pack(expanded=True)
    if pack.revision != read(Path(__file__).with_name("registration.json"))["edition"]:
        raise ValueError("Select the frozen parent")
    print("Parent matched.")

    def process(row):
        path = ROOT / row["id"]
        return survey(
            pack, path, "dev", live, row, Facets.model_validate(read(path / "terms.json"))
        )

    with ThreadPoolExecutor(max_workers=2) as workers:
        print("Total leads", sum(len(items) for items in workers.map(process, questions())))


if __name__ == "__main__":
    main()
