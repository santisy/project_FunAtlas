"""Extract old query vectors and anonymous scalar filters. No experimental answer fields."""

from __future__ import annotations

import io
from pathlib import Path

import numpy as np

from funatlas.studio.investigation_service import Request, _GenreSearch
from research.maker_workflows.architecture.common import (
    GENRES,
    check,
    digest,
    fingerprint,
    read,
    save,
    save_bytes,
)
from research.maker_workflows.architecture.trial import ED, opened
from research.maker_workflows.interaction.token_index import DOCS, LAB

HERE = Path("research/maker_workflows/vector_backends")
OUT = Path(".cache/work/vector_backends")
DATA = OUT / "input"


def array(name, values):
    output = io.BytesIO()
    np.save(output, np.asarray(values), allow_pickle=False)
    save_bytes(DATA / (name + ".npy"), output.getvalue())


def build(finder, notes, work, controls):
    check(finder.keys == list(notes) or list(finder.keys) == sorted(notes), "Misaligned edition")
    games = {n: i for i, n in enumerate(sorted({t["app"] for t in notes.values()}))}
    gmap = {name: i for i, name in enumerate(GENRES)}
    members = {
        g: sorted({games[r["app"]] for r in notes.values() if r["genre"] == g}) for g in GENRES
    }
    app = [games[notes[k]["app"]] for k in finder.keys]
    genre = [gmap[notes[k]["genre"]] for k in finder.keys]
    active = [int(int(digest(["active", k])[:6], 16) % 5 != 0) for k in finder.keys]
    array("metadata", np.asarray([genre, app, active], dtype=np.int32).T)
    array("corpus", finder.matrix)
    queries = []
    jobs = []
    ref = {}
    encoder = finder.lib.encoder
    for q, t in work.items():
        g = t["genre"]
        i = len(queries)
        queries.append(encoder.query(t["query"]))
        title = members[g][int(digest(["title", q]), 16) % len(members[g])]
        for label in ("global", "genre", "masked", "title"):
            jobs.append(dict(q=i, label=label, genre=gmap[g], game=title))
    for q, t in controls.items():
        check(work[q]["query"] == t["query"] and work[q]["genre"] == t["genre"], "Wrong split")
        r = Request(query=t["query"], genre=t["genre"], titles="genre_only")
        inv = _GenreSearch(finder, r, None)
        parts = t["parts"] + t["search"]
        check(len(parts) == 4, "Two search roles")
        items = []
        for s in parts:
            fixed = dict(
                context=finder.passage(inv.scope, inv.state, s),
                word=finder.lib.statements.search([s], inv.scope, inv.state, limit=40),
                semantic=finder.nearest(inv.eligible, [s])[0],
            )
            items.append(dict(id=len(jobs), **fixed))
            jobs.append(dict(q=len(queries), label="clause", genre=gmap[t["genre"]], game=-1))
            queries.append(encoder.query(s))
        ref[q] = items
        if len(ref) % 24 == 0:
            print("Prepared", len(ref), flush=True)
    check(len(jobs) == 1344 and len(queries) == 624, "Question counts")
    array("queries", np.array(queries, dtype=np.float32))
    save(DATA / "jobs.json", jobs)
    save(OUT / "fixed.json", ref)
    save(OUT / "material.json", {p.name: fingerprint(p) for p in sorted(DATA.iterdir())})


def main():
    notes = read(DOCS)
    with opened(ED) as (finder, _):
        build(finder, notes, read(LAB / "full/requests.json"), read(LAB / "client/requests.json"))
    print("Workload", digest(read(OUT / "material.json")), flush=True)


if __name__ == "__main__":
    main()
