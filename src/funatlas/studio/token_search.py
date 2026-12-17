"""Exact term, pooled and token matching over the same eligible reports, before selection."""

from __future__ import annotations

import sqlite3
from collections import deque
from collections.abc import Sequence
from threading import Lock
from weakref import finalize

import numpy as np
from numpy.typing import NDArray

from .evidence_search import Finder
from .investigation import Investigation
from .investigation_prompts import Focus
from .statement_index import Matrix
from .statement_search import expression
from .token_vectors import Index, Vectors, features

Scores = NDArray[np.float64]
Offsets = NDArray[np.intp]
_TEMP_LIMIT = 32 * 1024 * 1024


def standard(values: Matrix | Scores) -> Scores:
    scaled = np.asarray(values, dtype=np.float64)
    if not np.isfinite(scaled).all():
        raise ValueError("Invalid score")
    std = scaled.std(axis=0)
    return np.asarray(
        (scaled - scaled.mean(axis=0)) / np.where(std < 1e-7, 1, std), dtype=np.float64
    )


def maxima(rows: Matrix, starts: Offsets, query: Matrix) -> Matrix:
    """Maximum cosine per document for every retained query token. Limit scratch memory."""
    if (
        not len(starts)
        or starts[0] != 0
        or starts[-1] >= len(rows)
        or not len(query)
        or np.any(starts[1:] <= starts[:-1])
    ):
        raise ValueError("Expected nonempty documents and word tokens")
    out = np.empty((len(starts), len(query)), dtype=np.float32)
    offset = 0
    while offset < len(starts):
        lo = starts[offset]
        target = lo + _TEMP_LIMIT // len(query)
        end = max(offset + 1, int(np.searchsorted(starts, target, side="right")) - 1)
        if len(rows) <= target:
            end = len(starts)
        hi = starts[end] if end < len(starts) else len(rows)
        out[offset:end] = np.maximum.reduceat(
            rows[lo:hi] @ query.T, starts[offset:end] - lo, axis=0
        )
        offset = end
    return out


def assign(scores: Sequence[Scores], budget: int) -> list[int]:
    """Give each need its best distinct match on each round, including a clash for first."""
    if len(scores) not in (1, 2) or len(scores[0]) != len(scores[-1]):
        raise ValueError("Expected one or two scores per report")
    if not len(scores[0]) or budget <= 0:
        return []
    order = [np.argsort(-column, kind="stable").tolist() for column in scores]
    if len(order) == 1:
        return list(order[0][:budget])
    a, b = scores
    left, right = deque(order[0]), deque(order[1])
    result: list[int] = []
    used = set[int]()
    while len(result) < min(budget, len(a)):
        while left and left[0] in used:
            left.popleft()
        while right and right[0] in used:
            right.popleft()
        x, y = left[0], right[0]
        if len(a) - len(result) == 1:
            result.append(x)
            break
        if x == y:
            u = next(t for t in left if t not in used and t != x)
            v = next(t for t in right if t not in used and t != y)
            if a[x] + b[v] >= a[u] + b[y]:
                y = v
            else:
                x = u
        result.extend([x, y])
        used.update((x, y))
    return result[:budget]


class _Corpus:
    """A single current scope. All statistics exclude blocked documents and other genres."""

    def __init__(self, table: Index, finder: Finder, indices: tuple[int, ...], vocab: int):
        self.indices = indices
        self.keys = [finder.keys[i] for i in indices]
        self.matrix = finder.matrix[list(indices)]
        frequencies = np.zeros(vocab, dtype=np.float64)
        pieces = table.pieces
        offsets = table.offsets
        parts = []
        lengths = [0]
        for i in indices:
            a, b = offsets[i : i + 2]
            frequencies[np.unique(pieces[a:b])] += 1
            parts.append(table.rows[a:b])
            lengths.append(int(b - a))
        self.starts = np.cumsum(lengths[:-1], dtype=np.intp)
        self.rows = (
            table.rows if indices == tuple(range(len(finder.keys))) else np.concatenate(parts)
        )
        self.weights = 1 + np.log((1 + len(indices)) / (1 + frequencies))
        self.db = sqlite3.connect(":memory:", check_same_thread=False)
        finalize(self, self.db.close)
        with self.db:
            self.db.execute(
                "CREATE VIRTUAL TABLE docs USING fts5(text,tokenize='porter unicode61')"
            )
            self.db.executemany(
                "INSERT INTO docs(text) VALUES(?)",
                ((finder.lib.pack.notes[k].statement,) for k in self.keys),
            )
            self.db.execute("INSERT INTO docs(docs) VALUES('optimize')")
        self.db.execute("PRAGMA query_only=ON")

    def evaluate(self, text: str, encoded: Vectors) -> Scores:
        lexical = np.zeros(len(self.keys), dtype=np.float64)
        if term := expression([text]):
            for index, score in self.db.execute(
                "SELECT rowid, bm25(docs) FROM docs WHERE docs MATCH ?", (term,)
            ):
                lexical[index - 1] = -score
        exact = standard(lexical)
        dense = standard(self.matrix @ encoded.pooled)
        similarities = maxima(self.rows, self.starts, encoded.rows)
        per_token = standard(similarities)
        local = np.average(per_token, weights=self.weights[encoded.pieces], axis=1)
        return standard(dense + exact + standard(local))


class TokenSearch:
    """The multivector component uses the same frozen E5 features as the global search."""

    def __init__(self, finder: Finder, table: Index):
        if (
            finder.lib.encoder is None
            or table.edition != finder.lib.pack.revision
            or len(table.offsets) != len(finder.keys) + 1
        ):
            raise ValueError("Token search must use this server's release and encoder.")
        self.finder = finder
        self.encoder = finder.lib.encoder
        self.table = table
        self.lock = Lock()
        self.corpus: _Corpus | None = None

    def __call__(self, inv: Investigation, plan: Focus, limit: int) -> list[str]:
        if inv.finder is not self.finder or not 1 <= limit <= 96:
            raise ValueError("Unexpected investigation or selection size")
        if not inv.eligible:
            return []
        with self.lock:
            ids = tuple(inv.eligible)
            if not self.corpus or self.corpus.indices != ids:
                self.corpus = _Corpus(
                    self.table, self.finder, ids, self.encoder.tokenizer.get_vocab_size()
                )
            group = self.corpus
            question = inv.question.query
            scores = {
                t: group.evaluate(t, features(self.encoder, t, query=True))
                for t in dict.fromkeys([question, *plan.parts, *plan.search])
            }
            # Either column can be shared. Expand its sole entry for the other need.
            clauses, alternates = plan.parts, plan.search
            if len(clauses) not in (1, 2) or len(alternates) not in (1, 2):
                raise ValueError("Expected a clause and a search phrase per need")
            needs = [
                scores[question]
                + (scores[clauses[i % len(clauses)]] + scores[alternates[i % len(alternates)]]) / 2
                for i in range(max(len(clauses), len(alternates)))
            ]
            positions = assign(needs, limit * 2)
            return inv._distinct([group.keys[i] for i in positions])[:limit]
