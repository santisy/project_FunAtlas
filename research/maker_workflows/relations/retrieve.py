"""Compare graph walks without exposing identities to a planner or reader."""

from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path
from time import perf_counter

import numpy as np

from funatlas.config import Settings
from funatlas.embedding import Encoder
from funatlas.studio.handbook import Book, load_vectors
from funatlas.studio.statement_search import expression
from research.maker_workflows.architecture.common import BASE, GENRES, check, digest, read, save
from research.maker_workflows.interaction.acceleration import choose
from research.maker_workflows.interaction.projection import group, scale
from research.maker_workflows.interaction.token_index import DOCS, LAB, encode, open_index

from .walk import Walk, alternatives

AREA = Path(".cache/work/relations")
ED = BASE / "edition"


def article_db(items):
    db = sqlite3.connect(":memory:")
    with db:
        db.execute("CREATE VIRTUAL TABLE pages USING fts5(text, tokenize='porter unicode61')")
        db.executemany("INSERT INTO pages VALUES(?)", [(p.text,) for p in items])
        db.execute("INSERT INTO pages(pages) VALUES('optimize')")
    db.execute("PRAGMA query_only=ON")
    return db


def evaluate(db, t, vector, matrix):
    result = np.zeros(len(matrix), dtype=np.float64)
    if exp := expression([t]):
        for i, score in db.execute(
            "SELECT rowid, bm25(pages) FROM pages WHERE pages MATCH ?", (exp,)
        ):
            result[i - 1] = -score
    return scale(scale(result) + scale(matrix @ vector))


def blend(c, x):
    first = c["parts"]
    other = c["search"]
    return [
        x[c["query"]] + (x[k] + x[other[min(j, len(other) - 1)]]) / 2 for j, k in enumerate(first)
    ]


def rank(model, case, scope, notes, library):
    db, matrix, rows, fine, coarse = library
    q = case["query"]
    start = perf_counter()
    texts = dict.fromkeys([q, *case["parts"], *case["search"]])
    query = {t: encode(model, t, question=True) for t in texts}
    scores = blend(case, {t: scale(scope.evaluate(t, v)["combined"]) for t, v in query.items()})
    a = perf_counter()
    pages = blend(case, {t: evaluate(db, t, v.pooled, matrix) for t, v in query.items()})
    b = perf_counter()
    options = [alternatives(fine, coarse, rows, x, y) for x, y in zip(scores, pages, strict=True)]
    c = perf_counter()
    result = {name: choose([r[name] for r in options], scope.keys, notes) for name in options[0]}
    end = perf_counter()
    return result, [round(1000 * dt, 4) for dt in (a - start, b - a, c - b, end - c)]


def run(label):
    requests = read(LAB / label / "requests.json")
    notes = read(DOCS)
    check(
        all(set(t) == {"query", "parts", "genre", "search"} for t in requests.values()),
        "Scope leakage",
    )
    book = Book.model_validate_json((ED / "book.json").read_text())
    check(book.revision == read(ED / "index.json")["revision"], "Book edition")
    vectors = load_vectors(book, ED / "book.f32")
    docs, corpus, tokens, pieces, offsets = open_index()
    model = Encoder(Settings().cache)
    results = {}
    costs = {}
    for g in GENRES:
        ids = [i for i, k in enumerate(docs) if notes[k]["genre"] == g]
        scope = group(ids, corpus, docs, tokens, pieces, offsets, model.tokenizer.get_vocab_size())
        positions = [j for j, p in enumerate(book.pages) if p.genre == g]
        items = [book.pages[j] for j in positions]
        matrix = vectors[positions]
        membership = {e.key: i for i, p in enumerate(items) for e in p.entries}
        check(
            set(membership) == set(scope.keys)
            and len(membership) == sum(len(p.entries) for p in items),
            "Membership",
        )
        rows = np.asarray([membership[k] for k in scope.keys])
        db = article_db(items)
        try:
            library = (db, matrix, rows, Walk.build(scope.vectors, 12), Walk.build(matrix, 8))
            for q, c in requests.items():
                if c["genre"] != g:
                    continue
                results[q], costs[q] = rank(model, c, scope, notes, library)
                check(all(len(v) == len(set(v)) == 96 for v in results[q].values()), "Short panel")
        finally:
            db.close()
            scope.close()
        print(g, len(ids), len(items), len(results), flush=True)
    check(set(results) == set(requests), "Input loss")
    folder = AREA / label
    save(folder / "slates.json", results)
    if not (folder / "times.json").exists():
        save(folder / "times.json", costs)
    print(digest(results))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("group", choices=["client", "full"])
    run(p.parse_args().group)
