"""Scope-first exhaustive late interaction, lexical and pooled scores over identical texts."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass

import numpy as np

from funatlas.studio.statement_search import expression
from research.maker_workflows.architecture.common import check

from .token_index import Passage


def scale(values):
    """Per-query standardization. A missing lane has no effect."""
    scaled = np.asarray(values, dtype=np.float64)
    check(np.isfinite(scaled).all(), "Nonfinite score")
    sd = scaled.std(axis=0)
    safe = np.where(sd < 1e-7, 1, sd)
    return (scaled - scaled.mean(axis=0)) / safe


def maxsim(tokens, start, query):
    # Compute each query token's closest match at every eligible document.
    if (
        len(start) < 1
        or start[0] != 0
        or start[-1] >= len(tokens)
        or not np.all(start[1:] > start[:-1])
        or not len(query)
    ):
        raise ValueError("Token alignment")
    return np.maximum.reduceat(tokens @ query.T, start, axis=0)


def vector_scores(rows, offset, corpus, idf, passage: Passage):
    similarities = maxsim(rows, offset, passage.tokens)
    weights = idf[passage.ids]
    return dict(
        pooled=corpus @ passage.pooled,
        maxsim=similarities.mean(axis=1),
        weighted=np.average(similarities, weights=weights, axis=1),
        normalized=np.average(scale(similarities), weights=weights, axis=1),
    )


@dataclass
class Scope:
    keys: list[str]
    vectors: np.ndarray
    tokens: np.ndarray
    starts: np.ndarray
    idf: np.ndarray
    db: sqlite3.Connection

    def lexical(self, term):
        q = expression([term])
        res = np.zeros(len(self.keys), dtype=np.float64)
        if q:
            for i, rank in self.db.execute(
                "SELECT rowid, bm25(docs) FROM docs WHERE docs MATCH ?", (q,)
            ):
                res[i - 1] = -rank
        return res

    def evaluate(self, text, passage):
        word = self.lexical(text)
        scores = vector_scores(self.tokens, self.starts, self.vectors, self.idf, passage)
        scores["lexical"] = word
        # All mixtures use equal weights. Compare the underlying scores as well as each mixture.
        scores["hybrid"] = scale(scores["pooled"]) + scale(word)
        scores["late"] = scale(scores["normalized"]) + scale(word)
        scores["combined"] = scores["hybrid"] + scale(scores["normalized"])
        return scores

    def close(self):
        self.db.close()


def group(ids, corpus, notes, rows, pieces, cuts, vocab):
    check(0 < len(ids) <= len(notes) and len(ids) == len(set(ids)), "Bad scope")
    keys = list(notes)
    df = np.zeros(vocab, dtype=np.float64)
    slices = []
    indexes = []
    for i in ids:
        check(0 <= i < len(notes), "Bad scope position")
        start, end = cuts[i : i + 2]
        df[np.unique(pieces[start:end])] += 1
        slices.append(rows[start:end])
        indexes.append(keys[i])
    weights = 1 + np.log((1 + len(ids)) / (1 + df))
    db = sqlite3.connect(":memory:")
    with db:
        db.execute("CREATE VIRTUAL TABLE docs USING fts5(text,tokenize='porter unicode61')")
        db.executemany("INSERT INTO docs(text) VALUES(?)", ((notes[k],) for k in indexes))
        db.execute("INSERT INTO docs(docs) VALUES('optimize')")
    db.execute("PRAGMA query_only=ON")
    return Scope(
        indexes,
        corpus[ids],
        np.concatenate(slices),
        np.cumsum([0] + [len(v) for v in slices[:-1]], dtype=np.intp),
        weights,
        db,
    )
