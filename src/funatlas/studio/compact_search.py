"""Reuse a bounded, exact eligible matrix. Keep PostgreSQL's final contextual order."""

from __future__ import annotations

import json
from collections.abc import Sequence
from threading import Lock

import numpy as np
from numpy.typing import NDArray

from .design_evidence import Scope
from .evidence_search import Finder
from .release import SnapshotLibrary
from .revision_types import ReviewState
from .statement_index import WIDTH, Matrix
from .statement_search import PLAYERS

Positions = NDArray[np.intp]
_CONTEXT_LIMIT = 40
_GUARD = 0.001


def top(column: Matrix, n: int) -> Positions:
    """Match descending stable sorting, even at a tied selection boundary."""
    if n <= 0 or n >= len(column):
        return np.argsort(-column, kind="stable")[:n]
    boundary = np.partition(column, -n)[-n]
    above = np.flatnonzero(column > boundary)
    equal = np.flatnonzero(column == boundary)
    kept = np.concatenate((above, equal[: n - len(above)]))
    return kept[np.argsort(-column[kept], kind="stable")]


class _Slice:
    """One most recent eligibility vector. Cache no query, ranks or review text."""

    def __init__(self, matrix: Matrix):
        self.matrix = matrix
        self._lock = Lock()
        self._last: tuple[tuple[int, ...], Matrix] | None = None

    def rows(self, ids: tuple[int, ...]) -> Matrix:
        with self._lock:
            cached = self._last
            if cached and cached[0] == ids:
                return cached[1]
            if len(ids) == len(self.matrix) and ids == tuple(range(len(self.matrix))):
                return self.matrix
            block = self.matrix[np.asarray(ids, dtype=np.intp)]
            block.setflags(write=False)
            self._last = (ids, block)
            return block


class CompactFinder(Finder):
    """Keep the exact eligible order while avoiding repeated copies on adjacent searches."""

    def __init__(self, lib: SnapshotLibrary, matrix: Matrix):
        super().__init__(lib, matrix)
        self.statements = _Slice(matrix)

    def nearest(
        self, eligible: list[int], texts: Sequence[str], limit: int = 40
    ) -> list[list[str]]:
        if self.lib.encoder is None:
            raise ValueError("Missing vector search")
        if not texts:
            return []
        ids = tuple(eligible)
        query = np.asarray([self.lib.encoder.query(t) for t in texts], dtype=np.float32)
        if query.shape != (len(texts), WIDTH) or not np.isfinite(query).all():
            raise ValueError("Invalid statement query")
        scores = self.statements.rows(ids) @ query.T
        return [[self.keys[ids[i]] for i in top(col, limit)] for col in scores.T]


def load_context(finder: Finder) -> Matrix:
    """Read the pinned release's existing vectors once. Never ask for new embeddings."""
    rows = np.zeros_like(finder.matrix)
    with finder.lib.read() as conn:
        stream = conn.execute(
            """SELECT u.key,u.embedding::real[] AS vec
            FROM atlas_unit u JOIN atlas_source s
              ON (u.edition,u.ref)=(s.edition,s.ref)
            WHERE u.edition=%s AND s.channel IN ('review','discussion') AND u.kind<>'study'""",
            (finder.lib.edition,),
            binary=True,
        )
        for r in stream:
            if r["key"] not in finder.index or r["vec"] is None or len(r["vec"]) != WIDTH:
                raise ValueError("Unexpected player embedding")
            rows[finder.index[r["key"]]] = r["vec"]
    norms = np.linalg.norm(rows, axis=1, keepdims=True)
    if not np.allclose(norms, 1, atol=0.001):
        raise ValueError("Invalid or incomplete contextual vectors")
    rows /= norms
    rows.setflags(write=False)
    return rows


def shortlist(rows: Matrix, query: Matrix) -> Positions:
    """Retain an extra margin for numerical differences. PostgreSQL sorts all contenders."""
    norm = np.linalg.norm(query)
    if query.shape != (WIDTH,) or not np.isclose(norm, 1, atol=0.001):
        raise ValueError("Invalid query vector")
    if len(rows) <= _CONTEXT_LIMIT:
        return np.arange(len(rows), dtype=np.intp)
    scores = rows @ (query / norm)
    boundary = np.partition(scores, -_CONTEXT_LIMIT)[-_CONTEXT_LIMIT]
    return np.flatnonzero(scores >= boundary - _GUARD)


class ScopedFinder(CompactFinder):
    """Optional preselection on stored contextual vectors for exact player-channel requests."""

    def __init__(self, lib: SnapshotLibrary, matrix: Matrix):
        super().__init__(lib, matrix)
        self.context = _Slice(load_context(self))

    def passage(self, scope: Scope, reviews: ReviewState, text: str) -> list[str]:
        if scope.unresolved or scope.conflict or scope.catalog_only or not scope.channels:
            return []
        if not set(scope.channels) <= PLAYERS or scope.balanced:
            return super().passage(scope, reviews, text)
        if self.lib.encoder is None:
            raise ValueError("Missing vector search")
        ids = tuple(self.eligible(scope, reviews))
        if not ids:
            return []
        vector = self.lib.encoder.query(text)
        selected = shortlist(self.context.rows(ids), np.asarray(vector, dtype=np.float32))
        keys = [self.keys[ids[j]] for j in selected]
        with self.lib.read() as conn:
            rows = conn.execute(
                """SELECT key,1-(embedding <=> %s::vector) AS s
                FROM atlas_unit WHERE edition=%s AND key=ANY(%s::text[])
                AND embedding IS NOT NULL ORDER BY s DESC,key LIMIT 40""",
                (json.dumps(vector, allow_nan=False), self.lib.edition, keys),
            ).fetchall()
        answer = [r["key"] for r in rows]
        if len(answer) != min(len(ids), _CONTEXT_LIMIT) or not set(answer) <= set(keys):
            raise ValueError("Contextual evidence changed. Reopen the edition.")
        return answer
