"""Rank cases using only a question string. No target key reaches the ranker."""

from __future__ import annotations

import time
from contextlib import closing
from pathlib import Path

from funatlas.config import Settings
from funatlas.embedding import Encoder
from research.design_knowledge.audit import library

from ..assignment import INDEX, RANKS
from ..author import TASKS
from ..common import check, digest, fingerprint, read, save, seal
from .corpus import HERE, ROOT
from .expand import SKETCHES
from .search import MATRIX, Search
from .writers import PROBES

PLAYERS = Path(".cache/work/synthesis/notes.f32")
TOP = ROOT / "pools.json"


def queries():
    return {
        q: r["question"]
        for group in (read(PROBES), read(TASKS))
        for q, r in group.items()
        if r["status"] == "ok"
    }


def run():
    tasks = queries()
    seal(
        "t09-rank-inputs",
        source=fingerprint(HERE / "search.py"),
        program=fingerprint(HERE / "retrieve.py"),
        queries=digest(tasks),
        sketches=fingerprint(SKETCHES),
        updates=fingerprint(INDEX),
        players=fingerprint(PLAYERS),
    )
    started = time.monotonic()
    previous = read(RANKS)
    pack = library()
    encoder = Encoder(Settings().cache)
    print("Encoder and archive verified", flush=True)
    out = {}
    with closing(Search(pack, encoder, INDEX, read(SKETCHES), player_index=PLAYERS)) as engine:
        print(
            "Prepared indexes",
            len(engine.mixed.keys),
            len(engine.raw.keys),
            len(engine.intent.keys),
            int(time.monotonic() - started),
            "seconds",
            flush=True,
        )
        for i, (q, query) in enumerate(tasks.items(), 1):
            rankings = engine.rank(query, include_mixed=q not in previous)
            if q in previous:
                for method, prior in [("literal", "hybrid"), ("dense", "dense"), ("bm25", "bm25")]:
                    check(
                        rankings[method][:8] == previous[q][prior]["top"], "Literal ranking drift"
                    )
            out[q] = {lane: ids[:32] for lane, ids in rankings.items()}
            if i % 100 == 0:
                print(i, len(tasks), int(time.monotonic() - started), "seconds", flush=True)
    save(TOP, out)
    print("Ranked", len(out), seal("t10-pools", result=digest(out), vectors=fingerprint(MATRIX)))


if __name__ == "__main__":
    run()
