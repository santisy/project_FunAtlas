"""Compile an optional wiki index without seeing any user or experiment questions."""

import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from hashlib import sha256

from funatlas.flash import Flash
from funatlas.studio import mechanism_pages as wiki
from funatlas.studio.billing import SCALE
from funatlas.studio.mechanics import FACETS, facets
from funatlas.studio.retrieval import interleave
from funatlas.studio.snapshot import load
from funatlas.studio.statement_search import PLAYERS
from research.evidence_loop.meter import Tape

from .bench import ROOT, read, write
from .meter import EngineMeter

DIR = ROOT / "pages"


def ingredients(pack):
    """All pre-existing labels, independent of question. One window per topic."""
    groups = defaultdict(list)
    for k, note in pack.notes.items():
        if pack.sources[note.source].channel not in PLAYERS:
            continue
        for t in note.topics:
            groups[pack.topics[t].en].append(k)
        for f in facets(note.statement):
            groups[f].append(k)
    for title in sorted([*FACETS, *[t.en for t in pack.topics.values()]]):

        def order(k, title=title):
            exp = pack.notes[k].experience
            return (
                not bool(exp and exp.condition and exp.response),
                sha256((title + "/" + k).encode()).digest(),
            )

        ranked = interleave(pack, sorted(groups[title], key=order))
        # Prioritize diversity in title. All items remain full individual accounts.
        unique = {}
        for key in ranked:
            unique.setdefault(pack.apps[key], key)
        yield title, list(unique.values())[: wiki.MAX_ACCOUNTS]


def build(hosted=False):
    pack = load().pack
    inputs = list(ingredients(pack))
    DIR.mkdir(parents=True, exist_ok=True)
    folder = DIR / "candidates"
    folder.mkdir(exist_ok=True)
    write(DIR / "inputs.json", inputs)
    with ExitStack() as stack:
        meter = (
            EngineMeter(stack.enter_context(Flash()), ceiling=175 * SCALE // 100)
            if hosted
            else None
        )

        def one(task):
            i, (title, keys) = task
            code = f"p{i:02d}"
            call = Tape(ROOT / "calls" / "pages" / code, "wiki-" + code, meter)
            receipts = []
            try:
                page = wiki.compile_page(pack, call, receipts, title, keys)
                wiki.validate_page(pack, page)
                record = page.model_dump(mode="json")
                failure = None
            except RuntimeError as exc:
                if "invalid answer" not in str(exc):
                    raise
                failure = str(exc)
                record = None
            call.complete()
            obj = dict(
                title=title,
                window=keys,
                cost=call.cost,
                receipts=[r.model_dump(mode="json") for r in receipts],
                record=record,
                failure=failure,
            )
            path = folder / f"{code}.json"
            if path.exists() and read(path) != obj:
                raise ValueError("Compilation result changed")
            write(path, obj)
            return obj

        with ThreadPoolExecutor(max_workers=3) as workers:
            rows = list(workers.map(one, enumerate(inputs)))
    write(DIR / "manifest.json", rows)
    print(
        dict(
            total=len(rows),
            supported=sum(bool(o["record"] and o["record"]["entries"]) for o in rows),
            entries=sum(len(o["record"]["entries"]) for o in rows if o["record"]),
            errors=sum(o["failure"] is not None for o in rows),
            cost=sum(o["cost"] for o in rows) / SCALE,
        )
    )


def pages():
    return [
        wiki.Page.model_validate(x["record"])
        for x in read(DIR / "manifest.json")
        if x["record"] and x["record"]["entries"]
    ]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--hosted", action="store_true")
    build(parser.parse_args().hosted)
