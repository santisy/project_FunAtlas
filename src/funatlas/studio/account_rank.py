"""Fuse event terms before asking for a source judgment. No genre-specific examples."""

import re
import sqlite3
import unicodedata
from collections import defaultdict
from collections.abc import Iterable
from contextlib import closing

from .account_terms import Language
from .design_evidence import Scope
from .names import normalize
from .pack import Pack
from .retrieval import STOP
from .revision_types import ReviewState

NOISE = STOP | set(
    [
        "game",
        "games",
        "gaming",
        "make",
        "real",
        "when",
        "out",
        "there",
        "too",
        "other",
        "feature",
        "player",
        "players",
        "like",
        "played",
        "play",
        "playing",
        "was",
        "while",
        "after",
        "before",
        "during",
        "been",
        "just",
        "from",
        "every",
        "thing",
        "got",
        "has",
        "having",
        "want",
        "much",
        "doing",
    ]
)


def _phrases(terms: list[str], chinese: bool) -> tuple[str, str]:
    words: list[str] = []
    phrases: list[str] = []
    for term in terms:
        if chinese:
            runs = re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", term).casefold())
            parts = [run[i : i + 2] for run in runs for i in range(len(run) - 1)]
        else:
            parts = re.findall(r"[^\W_]+", normalize(term))
        if parts:
            phrases.append(" ".join(parts))
            words.extend(p for p in parts if chinese or (p not in NOISE and len(p) > 2))

    def clause(values: list[str]) -> str:
        return " OR ".join(f'"{w}"' for w in dict.fromkeys(values))

    return clause(phrases), clause(words)


def queries(terms: Language, *, chinese: bool = False) -> dict[str, float]:
    a, feature = _phrases(terms.interaction, chinese)
    b, situation = _phrases(terms.moment, chinese)
    _, effect = _phrases(terms.response, chinese)
    result: dict[str, float] = {}

    def include(weight: float, *parts: str) -> None:
        if all(parts):
            expr = " AND ".join(f"({part})" for part in parts)
            result[expr] = max(result.get(expr, 0), weight)

    include(2.5, a, b)
    include(2.2, a, situation)
    include(1.7, feature, b)
    include(1.5, feature, situation, effect)
    include(1.2, feature, situation)
    include(1.1, a)
    include(0.65, feature, effect)
    include(0.5, feature)
    return result


def rank_rows(db: sqlite3.Connection, terms: Language, *, chinese: bool = False) -> list[int]:
    """The table name is fixed. Query text enters SQLite as a bound phrase expression."""
    table = "schinese" if chinese else "english"
    scores: dict[int, float] = defaultdict(float)
    for expr, weight in queries(terms, chinese=chinese).items():
        cursor = db.execute(
            f"SELECT rowid FROM {table} WHERE {table} MATCH ? "
            f"ORDER BY bm25({table}), rowid LIMIT 96",
            (expr,),
        )
        for i, (row,) in enumerate(cursor):
            scores[row] += weight / (12 + i)
    return sorted(scores, key=lambda row: (-scores[row], row))


def eligible(pack: Pack, scope: Scope, excluded: set[str]) -> Iterable[tuple[str, str]]:
    if scope.conflict or scope.unresolved or scope.catalog_only:
        return
    for key, note in pack.notes.items():
        if key in excluded:
            continue
        app = pack.apps[key]
        if (scope.apps and app not in scope.apps) or (
            scope.genres and pack.genres.get(app) not in scope.genres
        ):
            continue
        channel = pack.sources[note.source].channel
        if channel not in {"review", "discussion"} or (
            scope.channels and channel not in scope.channels
        ):
            continue
        yield key, note.statement


def reviewed(
    pack: Pack,
    scope: Scope,
    reviews: ReviewState,
    terms: Language,
    prior: list[str],
    *,
    limit: int = 24,
) -> list[str]:
    """Use only reviewed English paraphrases, including those of other-language originals."""
    items = dict(eligible(pack, scope, set(reviews.excluded)))
    if not items:
        return []
    # These tables last one request. A new project exclusion cannot hit a stale cache.
    keys = sorted(items)
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE VIRTUAL TABLE english USING fts5(tokens, tokenize='porter unicode61')")
        db.executemany("INSERT INTO english(tokens) VALUES(?)", ((items[k],) for k in keys))
        extra = [keys[i - 1] for i in rank_rows(db, terms)]
    scores: dict[str, float] = defaultdict(float)
    for weight, group in [(1.0, prior), (1.05, extra)]:
        for i, key in enumerate(dict.fromkeys(group)):
            if key in items:
                scores[key] += weight / (10 + i)
    return sorted(scores, key=lambda k: (-scores[k], k))[:limit]
