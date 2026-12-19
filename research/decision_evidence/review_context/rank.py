"""Bind a source census and the two retrieval rankings before exposing a candidate."""

from __future__ import annotations

from collections import defaultdict
from contextlib import closing

import numpy as np

from funatlas.config import Settings
from funatlas.embedding import Encoder
from funatlas.encoder_assets import MODEL_REV

from ..common import REVISION, check, digest, fingerprint, read, save
from ..transfer.search import View, vectors
from .source import DATA, FRAME, SOURCE, TEMP

METHOD = "outside"
INDEX = TEMP / "alternative.f32"
RANKS = TEMP / "ranks.json"
PUBLIC = DATA / "review-ranks.json"
PLAN = SOURCE / "plan.md"


def inventory():
    return dict(
        edition=REVISION,
        sources=fingerprint(SOURCE / "source.py"),
        plan=fingerprint(PLAN),
        ranking=fingerprint(SOURCE / "rank.py"),
        encoder=MODEL_REV,
        policy=fingerprint(SOURCE.parents[0] / "transfer/search.py"),
        frame=fingerprint(FRAME),
        decisions=fingerprint(DATA / "link-grades.json"),
    )


def rebuild():
    from .schedule import draw

    frame = read(FRAME)
    rules = read(DATA / "link-grades.json")
    selected = draw(rules)
    check(len(selected) == 222, "Expected 222 assignments")
    rows = frame["items"]
    items = {}
    visible = defaultdict(set)
    for key, r in rows.items():
        if not r["anchor"]:
            items[key] = dict(state="index", text=r["text"])
            visible[r["app"]].add(key)
    encoder = Encoder(Settings().cache)
    print("Building", len(items), "passage vectors", flush=True)
    keys, matrix = vectors(encoder, items, INDEX)
    docs = {k: items[k]["text"] for k in keys}
    queries = {}
    with closing(View(keys, matrix, docs)) as view:
        for i, k in enumerate(sorted(selected), 1):
            local = visible[rules[k]["app"]]
            query = frame["queries"][k]
            if local:
                ranks = view.rank(query, np.asarray(encoder.query(query), dtype=np.float64))
                order = {
                    m: [x for x in v if x in local]
                    for m, v in [("lexical", ranks.lexical), ("dense", ranks.dense)]
                }
            else:
                order = dict(lexical=[], dense=[])
            queries[k] = order
            if i % 50 == 0:
                print("Ranked", i, flush=True)
    save(RANKS, queries)
    print("Ranked", len(queries), "queries", flush=True)
    # Replace long internal passage digests with stable offsets in the sorted list.
    items_list = sorted(rows)
    position = {k: i for i, k in enumerate(items_list)}
    orders = {
        k: {m: [position[i] for i in seq] for m, seq in ranks.items()}
        for k, ranks in queries.items()
    }
    summary = dict(
        inputs=inventory(),
        counts=frame["counts"],
        index=fingerprint(INDEX),
        candidates=[
            dict(
                app=r["app"],
                document=r["document"],
                language=r["language"],
                anchor=r["anchor"],
                span=r["span"],
                characters=len(r["text"]),
            )
            for k in items_list
            for r in [rows[k]]
        ],
        orders=orders,
        raw_order=digest(queries),
    )
    save(PUBLIC, summary)


if __name__ == "__main__":
    save(SOURCE / "before.json", inventory())
    rebuild()
