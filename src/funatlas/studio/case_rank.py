"""Match a question to two channels separately, then score each same-title join."""

import sqlite3
from collections.abc import Iterable
from contextlib import closing
from dataclasses import dataclass
from typing import Literal

import numpy as np

from .pack import Pack
from .statement_index import Matrix
from .statement_search import expression
from .token_search import Scores, standard

type Pair = tuple[str, str]  # Announcement first, account second.
type Match = Literal["operation", "nearby", "untagged"]
type Method = Literal["independent", "joint", "operation", "mixed"]


@dataclass(frozen=True)
class Candidate:
    change: str
    player: str
    timing: int | None  # Review minus announcement, in seconds.
    match: Match = "untagged"


@dataclass(frozen=True)
class Scored:
    case: Candidate
    title: int
    retrieval: float
    affinity: float

    @property
    def joint(self) -> float:
        return self.retrieval + self.affinity


def lexical(pack: Pack, keys: list[str], text: str) -> Scores:
    """Use statistics from eligible statements in just one role."""
    result = np.zeros(len(keys), dtype=np.float64)
    if query := expression([text]):
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute("CREATE VIRTUAL TABLE docs USING fts5(t,tokenize='porter unicode61')")
            db.executemany("INSERT INTO docs VALUES(?)", ((pack.notes[k].statement,) for k in keys))
            for i, score in db.execute(
                "SELECT rowid,bm25(docs) FROM docs WHERE docs MATCH ?", (query,)
            ):
                result[i - 1] = -score
    return result


def scores(
    pack: Pack, keys: list[str], rows: Matrix, vector: Matrix, text: str
) -> dict[str, float]:
    raw = standard(lexical(pack, keys, text)) + standard(rows @ vector)
    return dict(zip(keys, standard(raw).tolist(), strict=True))


def combined(
    pack: Pack, candidates: list[Candidate], index: dict[str, Matrix], vector: Matrix, text: str
) -> list[Scored]:
    if not candidates:
        return []

    def role(keys: Iterable[str]) -> dict[str, float]:
        unique = sorted(set(keys))
        return scores(pack, unique, np.stack([index[k] for k in unique]), vector, text)

    updates = role(c.change for c in candidates)
    players = role(c.player for c in candidates)
    relation = standard(
        np.array([np.dot(index[c.change], index[c.player]) for c in candidates], dtype=np.float64)
    )
    return [
        Scored(c, pack.apps[c.change], updates[c.change] + players[c.player], float(edge))
        for c, edge in zip(candidates, relation, strict=True)
    ]


def choose(items: list[Scored], method: Method, limit: int) -> list[Candidate]:
    """Apply optional match constraints. Return at most one pair per game."""

    def key(item: Scored) -> tuple[float, str, str]:
        score = item.retrieval if method == "independent" else item.joint
        return -score, item.case.change, item.case.player

    ranked = sorted(items, key=key)
    used: set[int] = set()
    selected: list[Candidate] = []

    def take(group: Iterable[Scored], stop: int) -> None:
        for item in group:
            if len(selected) == stop:
                break
            if item.title not in used:
                used.add(item.title)
                selected.append(item.case)

    if method in {"operation", "mixed"}:
        strict = (r for r in ranked if r.case.match == "operation")
        take(strict, limit if method == "operation" else (limit + 1) // 2)
    if method != "operation":
        take(ranked, limit)
    return selected
