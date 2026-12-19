"""Scope before ranking. Return the actual statements, their search path and checked neighbors."""

from __future__ import annotations

import re
import sqlite3
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from functools import cached_property
from threading import Lock
from typing import Annotated, Any, Literal, Protocol
from weakref import finalize

from pydantic import Field, StringConstraints

from funatlas.studio.design_evidence import APP
from funatlas.studio.discovery import timestamp
from funatlas.studio.genres import Genre
from funatlas.studio.names import normalize
from funatlas.studio.sources import Key, Record
from funatlas.studio.statement_search import expression
from research.decision_evidence.transfer import search as historical

from .knowledge import Knowledge, Link, Role
from .reviewed import outside_ok


class Fusion(Protocol):
    def __call__(self, *lanes: Iterable[str]) -> list[str]: ...


fuse: Fusion = historical.fuse
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1200)]
Detail = Literal["condition", "response", "condition_and_response"]
TOKEN = re.compile("\x01([^\x02]+)\x02")
CLAUSE = re.compile(r"[.!?;\n]|\b(?:but|whereas|instead|however|while)\b", flags=re.I)


class Scope(Record):
    """All supplied constraints apply together. A game is a Steam app ID."""

    app: int | None = Field(default=None, strict=True, gt=0, le=9999999999)
    genre: Genre | None = None
    role: Role | None = None
    topic: Key | None = None
    tradeoff: Key | None = None
    detail: Detail | None = None


class Query(Record):
    text: Text
    scope: Scope = Scope()
    limit: int = Field(default=4, ge=1, le=8, strict=True)


class VectorIndex(Protocol):
    def rank(self, text: str, eligible: set[str]) -> list[str]: ...


@dataclass(frozen=True)
class Selection:
    keys: tuple[str, ...]
    via: dict[str, str]
    matched: dict[str, tuple[str, ...]]
    links: tuple[Link, ...]
    scope: Scope
    eligible: int
    matches: int
    method: str
    issue: str | None = None


class Search:
    def __init__(self, knowledge: Knowledge, vectors: VectorIndex | None = None):
        self.k = knowledge
        self.vectors = vectors
        self.keys = tuple(sorted(knowledge.index))
        self._lock = Lock()
        db = self.db = sqlite3.connect(":memory:", check_same_thread=False)
        finalize(self, db.close)
        with db:
            db.execute("CREATE VIRTUAL TABLE notes USING fts5(text,tokenize='porter unicode61')")
            db.executemany(
                "INSERT INTO notes VALUES(?)",
                ((self.k.pack.notes[key].statement,) for key in self.keys),
            )
            db.execute("INSERT INTO notes(notes) VALUES('optimize')")
        db.execute("PRAGMA query_only=ON")

    def close(self) -> None:
        self.db.close()

    @cached_property
    def public(self) -> frozenset[str]:
        """Only the original screened subset. Exclude operator material even if it looks safe."""
        if self.k.hosted is not None:
            return self.k.hosted.intersection(self.keys)
        p = self.k.pack
        return frozenset(
            key
            for key, row in self.k.index.items()
            if row.admission == "snapshot"
            and outside_ok(p.listing(key).title, p.notes[key].statement)
        )

    def titles(
        self, text: str, *, blocked: set[str] | frozenset[str] = frozenset()
    ) -> list[dict[str, Any]]:
        term = normalize(text)
        if not term:
            return []
        p = self.k.pack
        hits = {a.app for a in p.names.terms.get(term, [])}
        items = sorted(
            (
                app
                for app, g in p.catalog.items()
                if app in hits
                or term in normalize(g.title)
                or (term.isdigit() and str(app) == term)
            ),
            key=lambda a: (a not in hits and str(a) != term, len(p.catalog[a].title), a),
        )
        return [
            dict(
                app=a,
                game=p.catalog[a].title,
                genre=p.genres[a],
                references=len(self.k.by_app.get(a, frozenset()).difference(blocked)),
            )
            for a in items[:12]
        ]

    def _scope(
        self, q: Query, auto: bool, subject: str | None, inherited: bool
    ) -> tuple[Scope, str | None]:
        s, p = q.scope, self.k.pack
        if s.topic and s.topic not in p.topics:
            raise ValueError("Unknown topic. Request the list of design questions.")
        if s.tradeoff and s.tradeoff not in self.k.questions:
            raise ValueError("Unknown tradeoff. Request the list of design questions.")
        if auto:
            # Search terms may omit the named game. An explicit ID pins the search.
            # Resolve each field separately so an accidental join cannot create a title.
            fields = [subject, q.text] if subject and subject != q.text else [q.text]
            ids = {int(v) for text in fields for v in APP.findall(text)}
            if s.app and not inherited:
                ids.add(s.app)
            if not ids:
                ids.update(p.names.match(fields[0]))
                if not ids and len(fields) > 1:
                    ids.update(p.names.match(q.text))
            if len(ids) > 1:
                return s, "Multiple games match. Choose an app ID for each search."
            if ids:
                s = s.model_copy(update={"app": next(iter(ids))})
        if s.app is not None and s.app not in p.catalog:
            return s, "Unknown game. Look up the title before transferring an example."
        if s.app is not None and s.genre and p.genres.get(s.app) != s.genre:
            return s, "The requested game is outside the selected genre."
        return s, None

    def eligible(self, s: Scope, blocked: set[str] | frozenset[str], public: bool) -> set[str]:
        p = self.k.pack
        pool = set(self.k.by_app.get(s.app, ())) if s.app is not None else set(self.keys)
        pool.difference_update(blocked)
        if public:
            pool.intersection_update(self.public)
        if s.detail:
            pool.intersection_update(p.player_details[s.detail])
        if not (s.genre or s.topic or s.role or s.tradeoff):
            return pool
        return {
            key
            for key in pool
            if (
                (not s.genre or p.genres[p.apps[key]] == s.genre)
                and (not s.topic or s.topic in p.notes[key].topics)
                and (not s.role or self.k.index[key].role == s.role)
                and (not s.tradeoff or s.tradeoff in self.k.index[key].tradeoffs)
            )
        }

    def _lexical(self, text: str, eligible: set[str], size: int) -> dict[str, tuple[str, ...]]:
        where = expression([text])
        if not where or not eligible:
            return {}
        output = {}
        with self._lock:
            rows = self.db.execute(
                "SELECT rowid,highlight(notes,0,char(1),char(2)) FROM notes "
                "WHERE notes MATCH ? ORDER BY rank,rowid",
                (where,),
            )
            try:
                for ix, marked in rows:
                    key = self.keys[ix - 1]
                    if key in eligible:
                        output[key] = tuple(dict.fromkeys(TOKEN.findall(marked)))
                        if len(output) == size:
                            break
            finally:
                rows.close()
        return output

    def run(
        self,
        q: Query,
        *,
        blocked: set[str] | frozenset[str] = frozenset(),
        public: bool = False,
        plain: bool = False,
        auto: bool = True,
        subject: str | None = None,
        inherited: bool = False,
    ) -> Selection:
        """Keep the strongest literal result. Check separate parts of a question and linked accounts."""
        scope, issue = self._scope(q, auto, subject, inherited)
        method = "bm25" if plain else "bm25+questions+links"
        if self.vectors is not None and not plain:
            method += "+e5"
        available = self.eligible(scope, blocked, public) if not issue else set()
        if not available:
            return Selection(
                (),
                {},
                {},
                (),
                scope,
                0,
                0,
                method,
                issue or "No references in this scope. Check the filters or choose another title.",
            )
        literal = self._lexical(q.text, available, 80)
        if plain:
            keys = tuple(literal)[: q.limit]
            return Selection(
                keys,
                dict.fromkeys(keys, "literal"),
                literal,
                (),
                scope,
                len(available),
                len(literal),
                method,
                None if keys else "No matching words.",
            )
        lanes = [list(literal)]
        origin = dict.fromkeys(literal, "literal")
        matches = literal.copy()
        parts = list(dict.fromkeys(t.strip() for t in CLAUSE.split(q.text) if t.strip()))
        if len(parts) > 1:
            for part in parts[:4]:
                if len(expression([part]).split(" OR ")) < 2:
                    continue
                hits = self._lexical(part, available, 80)
                if hits:
                    lanes.append(list(hits))
                    for k, terms in hits.items():
                        origin.setdefault(k, "part of question")
                        matches.setdefault(k, terms)
        if self.vectors is not None:
            dense = [k for k in self.vectors.rank(q.text, available) if k in available][:80]
            for k in dense:
                origin.setdefault(k, "semantic neighbor")
            lanes.append(dense)

        # A link can add a perspective. It must never displace the best direct match.
        candidates = [*list(literal)[:1], *fuse(*lanes)]
        p = self.k.pack
        documents: set[str] = set()
        statements: set[str] = set()
        selected: dict[str, str] = {}

        def take(key: str, via: str) -> bool:
            n = p.notes[key]
            sentence = " ".join(n.statement.casefold().split())
            if len(selected) >= q.limit or n.digest in documents or sentence in statements:
                return False
            selected[key] = via
            documents.add(n.digest)
            statements.add(sentence)
            return True

        for k in dict.fromkeys(candidates):
            if len(selected) == q.limit:
                break
            if not take(k, origin[k]):
                continue
            for e in sorted(
                self.k.related([k], available),
                key=lambda e: (
                    e.other(k) not in matches,
                    e.kind != "different_reactions",
                    e.receipt,
                ),
            ):
                other = e.other(k)
                if take(other, "checked link"):
                    break
        keys = tuple(selected)
        return Selection(
            keys,
            selected,
            {k: matches[k] for k in keys if k in matches},
            tuple(self.k.related(list(keys), set(keys))),
            scope,
            len(available),
            len(literal),
            method,
            None if keys else "No matching words in scope. Try the player action or a rule.",
        )

    def card(self, key: str) -> dict[str, Any]:
        p = self.k.pack
        n = p.notes[key]
        row = self.k.index[key]
        src = p.sources[n.source]
        return dict(
            key=key,
            receipt=row.receipt,
            app=p.apps[key],
            game=p.listing(key).title,
            date=timestamp(src.created),
            version=n.version,
            role=row.role,
            source=src.channel,
            statement=n.statement,
            limit=n.limit,
            topics=n.topics,
            tradeoffs=list(row.tradeoffs),
            admission=row.admission,
        )

    def render(self, hit: Selection) -> dict[str, Any]:
        counts = Counter(q for k in hit.keys for q in self.k.index[k].tradeoffs)
        themes = (
            [hit.scope.tradeoff] if hit.scope.tradeoff else [q for q, _ in counts.most_common(2)]
        )
        return {
            "scope": hit.scope.model_dump(exclude_none=True),
            "method": hit.method,
            "eligible": hit.eligible,
            "literal_candidates_up_to_80": hit.matches,
            "clarification": hit.issue,
            "references": [
                {**self.card(k), "via": hit.via[k], "matched_words": list(hit.matched.get(k, ()))}
                for k in hit.keys
            ],
            "connections": [e.model_dump() for e in hit.links],
            "editorial_questions": [self.k.questions[q].model_dump() for q in themes]
            if hit.keys
            else [],
        }

    def model_rows(self, keys: tuple[str, ...]) -> list[dict[str, Any]]:
        """A small shared presentation for both search arms and for explicit hosted consultation."""
        if len(keys) > 8 or not set(keys).issubset(self.public):
            raise ValueError("Use only screened public notes in a hosted question.")
        rows = []
        for i, k in enumerate(keys, 1):
            row = self.card(k)
            if row["admission"] != "snapshot" or not outside_ok(row["game"], row["statement"]):
                raise ValueError("The selected record is no longer eligible for hosted use.")
            rows.append(
                dict(
                    id=f"R{i}",
                    game=row["game"],
                    date=row["date"],
                    role=row["role"],
                    text=row["statement"],
                )
            )
        return rows
