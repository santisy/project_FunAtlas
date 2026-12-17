"""Search single-player statements without lexical hits from titles or generated tags."""

import sqlite3
from collections.abc import Iterable, Sequence
from threading import Lock
from weakref import finalize

from .design_evidence import Scope
from .examples import GENERIC
from .names import normalize
from .pack import Pack
from .retrieval import STOP
from .revision_types import ReviewState

# Corpus entries are English paraphrases. Never use this vocabulary as a test of relevance.
_REQUEST_WORDS = """is it on as if at so im my i could has while am had being me its find playing deciding
whether designer someone one another experience experiences made other somebody get make
planning specific describe describing report account would example details happening
happens happened want to in of an or a like be by may seeking we trying concrete tell real
do some you their ask examples person us any actually looking reports mention terms"""
_FILLER = STOP | GENERIC | frozenset(_REQUEST_WORDS.split())
PLAYERS = frozenset({"review", "discussion"})


def expression(phrases: Iterable[str]) -> str:
    """Only quoted literal tokens become FTS5 syntax. Repeated rewrites cannot add votes."""
    terms = dict.fromkeys(
        w
        for p in phrases
        for w in normalize(p).split()
        if (1 < len(w) <= 48 or (w.isdigit() and len(w) <= 12)) and w not in _FILLER
    )
    return " OR ".join(f'"{t}"' for t in list(terms)[:80])


class Statements:
    """One read-only BM25 index per immutable snapshot, shared by local MCP workers.

    Only reviewed notes are indexed. Project filters are evaluated on each request.
    The read lock protects Python builds with multi-thread rather than serialized SQLite.
    """

    def __init__(self, pack: Pack) -> None:
        db = sqlite3.connect(":memory:", check_same_thread=False)
        finalize(self, db.close)
        self._db = db
        self._lock = Lock()
        self._pack = pack
        self._keys = sorted(
            k for k, n in pack.notes.items() if pack.sources[n.source].channel in PLAYERS
        )
        with db:
            db.execute(
                "CREATE VIRTUAL TABLE notes USING fts5(sentence, tokenize='porter unicode61')"
            )
            db.executemany(
                "INSERT INTO notes VALUES(?)", ((pack.notes[k].statement,) for k in self._keys)
            )
            db.execute("INSERT INTO notes(notes) VALUES('optimize')")
        db.execute("PRAGMA query_only=ON")

    def search(
        self,
        phrases: Sequence[str],
        scope: Scope,
        reviews: ReviewState,
        *,
        topic: str | None = None,
        kind: str | None = None,
        limit: int = 40,
    ) -> list[str]:
        if (
            scope.conflict
            or scope.unresolved
            or scope.catalog_only
            or limit <= 0
            or not scope.channels
            or not set(scope.channels) <= PLAYERS
        ):
            return []
        query = expression(phrases)
        if not query:
            return []
        pack = self._pack
        excluded = set(reviews.excluded)
        result = []
        with self._lock:
            rows = self._db.execute(
                "SELECT rowid FROM notes WHERE notes MATCH ? ORDER BY rank,rowid", (query,)
            )
            for (row_id,) in rows:
                key = self._keys[row_id - 1]
                app = pack.apps[key]
                note = pack.notes[key]
                if (
                    key in excluded
                    or (scope.apps and app not in scope.apps)
                    or (scope.genres and pack.genres.get(app) not in scope.genres)
                    or pack.sources[note.source].channel not in scope.channels
                    or (topic and topic not in note.topics)
                    or (kind and kind != note.kind)
                ):
                    continue
                result.append(key)
                if len(result) == limit:
                    break
            rows.close()
        return result


def weave(*rankings: Sequence[str]) -> list[str]:
    """Admit each lane's next item in turn. Never equate rank with evidence quality."""
    return list(
        dict.fromkeys(
            lane[i]
            for i in range(max(map(len, rankings), default=0))
            for lane in rankings
            if i < len(lane)
        )
    )
