"""Use linked topic pages for navigation. They never expand source scope or replace citations."""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import zip_longest
from math import fsum
from threading import Lock
from weakref import finalize

import numpy as np

from .evidence_search import Finder
from .handbook import Book, admissible
from .statement_index import Matrix
from .statement_search import expression, weave


def combine[T: (int, str)](*lanes: Sequence[T], depth: int = 40) -> list[T]:
    """RRF over bounded lists. Ranks start at one. Order-independent sums handle equal scores."""
    ranks: dict[T, list[float]] = {}
    for lane in lanes:
        for i, k in enumerate(dict.fromkeys(lane[:depth]), 1):
            ranks.setdefault(k, []).append(1 / (60 + i))
    return sorted(ranks, key=lambda k: (-fsum(ranks[k]), k))


@dataclass(frozen=True)
class Route:
    keys: tuple[str, ...]
    visited: tuple[int, ...]
    linked: tuple[int, ...]


class Shelf:
    """One frozen title and evidence index. Only visible pages can participate in a query."""

    def __init__(self, book: Book, matrix: Matrix, finder: Finder, *, complete: bool = True):
        book.validate_pack(finder.lib.pack, exhaustive=complete)
        if len(book.pages) != len(matrix):
            raise ValueError("Handbook index does not match this edition")
        self.book = book
        self.matrix = matrix
        self.revision = book.revision
        self.finder = finder
        self.ids = {e.key: i for i, p in enumerate(book.pages) for e in p.entries}
        self.opinions = {e.key: e.attitude for p in book.pages for e in p.entries}
        self.abstracts = {h.key: h.summary for p in book.pages for h in p.headings}
        self.lock = Lock()
        sql = sqlite3.connect(":memory:", check_same_thread=False)
        finalize(self, sql.close)
        with sql:
            sql.execute(
                "CREATE VIRTUAL TABLE pages USING fts5(heading,body,tokenize='porter unicode61')"
            )
            sql.executemany(
                "INSERT INTO pages VALUES(?,?)",
                ((p.title, " ".join(h.summary for h in p.headings)) for p in book.pages),
            )
            sql.execute("INSERT INTO pages(pages) VALUES('optimize')")
        sql.execute("PRAGMA query_only=ON")
        self.db = sql

    def visible(self, allowed: Sequence[int]) -> list[int]:
        return admissible(self.book.pages, (self.finder.keys[i] for i in allowed))

    def words(self, text: str, visible: set[int]) -> list[int]:
        terms = expression([text])
        if not terms:
            return []
        with self.lock:
            rows = self.db.execute(
                "SELECT rowid FROM pages WHERE pages MATCH ? ORDER BY rank,rowid", (terms,)
            )
            try:
                result = []
                for (row,) in rows:
                    if row - 1 in visible:
                        result.append(row - 1)
                    if len(result) >= 40:
                        break
                return result
            finally:
                rows.close()

    def related(self, idx: int, visible: Sequence[int], limit: int = 3) -> list[int]:
        """Directed links by page similarity, recomputed inside the requested scope."""
        if idx not in visible:
            raise ValueError("The requested page is absent from this view")
        selected = self.book.pages[idx]
        options = [v for v in visible if v != idx and self.book.pages[v].genre == selected.genre]
        if not options:
            return []
        sim = self.matrix[options] @ self.matrix[idx]
        return [options[i] for i in np.argsort(-sim, kind="stable")[:limit]]

    def route(
        self,
        visible: Sequence[int],
        text: str,
        direct: Sequence[str],
        previous: Sequence[str],
        endorsed: Sequence[str],
        *,
        opinions: bool,
    ) -> Route:
        """Intersect a search with visible pages and follow one link from relevant prior sources."""
        if not visible:
            return Route((), (), ())
        encoder = self.finder.lib.encoder
        if not encoder:
            raise ValueError("Missing encoder")
        query = np.asarray(encoder.query(text), dtype=np.float32)
        mask = set(visible)
        lexical = self.words(text, mask)
        sim = self.matrix[list(visible)] @ query
        dense = [visible[i] for i in np.argsort(-sim, kind="stable")[:40]]

        def origins(keys: Sequence[str]) -> list[int]:
            return list(
                dict.fromkeys(self.ids[k] for k in keys if k in self.ids and self.ids[k] in mask)
            )

        ranked = combine(dense, lexical, origins(direct))
        roots = origins(endorsed)
        nearby = {j for i in roots for j in self.related(i, visible)}
        linked = [i for i in ranked[:12] if i in nearby]
        repeat = [i for i in ranked[:12] if i in roots]
        # Keep a direct route if none of the linked pages matches the new topic.
        pages = list(
            dict.fromkeys(
                i for row in zip_longest(ranked, repeat, linked) for i in row if i is not None
            )
        )[:8]
        old = set(previous)
        order = {k: i for i, k in enumerate(direct)}

        def relevance(k: str) -> tuple[int, float, str]:
            idx = self.finder.index[k]
            return (order.get(k, len(order)), -float(self.finder.matrix[idx] @ query), k)

        lanes = []
        counter = []
        for page in pages:
            records = [e.key for e in self.book.pages[page].entries]
            current = sorted((k for k in records if k not in old), key=relevance)
            if not current:
                continue
            lanes.append(current)
            # A counter-position only makes sense on the same aspect. Unknown is never opposite.
            prior = [k for k in endorsed if k in records]
            anchor = (prior or current)[0]
            polarity = self.opinions[anchor]
            other = {"+": "-", "-": "+"}.get(polarity)
            if opinions and other:
                alternative = next((k for k in current if self.opinions[k] == other), None)
                if alternative is not None:
                    if not prior:
                        counter.append(anchor)
                    counter.append(alternative)
        plain = weave(*lanes)
        keys = weave(plain, counter) if counter else plain
        return Route(tuple(keys), tuple(pages), tuple(i for i in linked if i in pages))

    def hints(
        self, visible: Sequence[int], keys: Sequence[str], *, opinions: bool
    ) -> dict[str, dict[str, str]]:
        """The only summaries exposed to a reader refer to a report in its own window."""
        result = {}
        mask = set(visible)
        for k in keys:
            if k not in self.ids or self.ids[k] not in mask:
                continue
            item = {"topic": self.book.pages[self.ids[k]].title}
            if k in self.abstracts:
                item["digest"] = self.abstracts[k]
            if opinions:
                item["view"] = self.opinions[k]
            result[k] = item
        return result
