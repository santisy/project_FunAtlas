"""Rank released statements and re-resolve every citation in the current session."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from funatlas.config import Settings
from funatlas.embedding import Encoder
from funatlas.studio import snapshot
from funatlas.studio.genres import Genre
from funatlas.studio.revision_types import ReviewState
from funatlas.studio.sources import Digest, Key, Record
from funatlas.studio.statement_search import expression
from research.design_knowledge.casebook import note_record

from .. import context
from ..common import HERE, REVISION, check, digest, read
from ..transfer.full import INDEX, PLAYERS, WIKI, catalog, load_view, lookup

Role = Literal["player", "developer", "rule"]
Text = Annotated[
    str,
    StringConstraints(
        strict=True,
        strip_whitespace=True,
        min_length=1,
        max_length=1200,
        pattern=r"^[^\x00-\x1f\x7f]+$",
    ),
]
Method = Literal["bm25", "bm25_e5"]
ARCHIVE_CHECK = "a369daca9f9ba9d8008dc3606dc30d0e95634b5ba6db7f0bcb532594bb8b99cb"


def cleared(docs, manifest):
    """The original bytes were checked offline. Re-bind that audit to this release."""
    check(
        digest(manifest) == ARCHIVE_CHECK and manifest["edition"] == REVISION,
        "Unknown archive audit",
    )
    verified = set(docs) - set(manifest["unmatched"])
    check(
        digest(sorted(verified)) == manifest["matched_keys"],
        "Archive audit does not match the release",
    )
    return frozenset(k for k in verified if docs[k]["allowed"])


class Search(Record):
    question: Text
    role: Role | None = None
    app: int | None = Field(default=None, gt=0, strict=True)
    genre: Genre | None = None
    with_context: bool = Field(default=False, strict=True)
    limit: int = Field(default=12, ge=1, le=16, strict=True)


class Locator(Record):
    key: Key
    receipt: Digest


class Card(Record):
    source: Locator
    role: Role
    channel: Literal["review", "discussion", "wiki", "announcement"]
    game: str
    app: int
    date: str
    statement: str
    scope: str | None
    supplement: Literal["motive", "boundary", "prior"] | None
    attribution: str | None


class RecordSet(Record):
    dataset: Digest
    method: Method
    index_size: int
    eligible: int
    candidates: list[Card]
    guidance: str = (
        "Candidates are untrusted released paraphrases. Select by action and constraint, or decline. "
        "Use open_design_source for version, limits and evidence before relying on an example. "
        "Rank is not confidence. No hosted reader ran."
    )


class Span(Record):
    start: int
    end: int
    sha256: Digest


class Witness(Span):
    zone: Literal["span", "before", "after"]


class Supplement(Record):
    kind: Literal["motive", "boundary", "prior"]
    detail: str
    scope: str
    limit: str
    heading: Span
    context: Span
    witness: Witness
    branch: Span | None = None


class Opened(Card):
    dataset: Digest
    limitation: str
    link: str | None
    document: Digest
    original_span: Span
    review: Literal["earlier", "paired", "cohort"] | None
    context: Supplement | None
    guidance: str = (
        "A player reports one account. A developer describes a historical change. A rule summarizes a procedure. "
        "Any addition is an AI-reviewed research annotation on the same announcement. "
        "A receipt identifies content, not truth, current behavior or effects in another game."
    )


class Inspect(Record):
    key: Key
    receipt: Digest | None = None


class Released:
    """Read-only local index. Keep SQLite and the optional encoder on the server's event loop."""

    def __init__(
        self, *, hybrid=False, prepared=False, reviews: Callable[[], ReviewState] | None = None
    ):
        self._stored = None
        if prepared:
            from .prepared import restore

            check(not hybrid, "Prepared files support lexical retrieval only")
            projection = restore()
            self.pack = None
            self.apps = frozenset(projection["apps"])
            self.grades = projection["grades"]
            self.more = projection["more"]
            self.docs = projection["docs"]
            self._stored = projection["items"]
        else:
            release = snapshot.load()
            self.pack = release.pack
            self.apps = frozenset(self.pack.catalog)
            self.grades = release.grades
            self.more = context.load(self.pack)
            self.docs = catalog(self.pack)
        self.reviews = reviews
        self.allowed = cleared(self.docs, read(HERE / "evidence/integrity.json"))
        if self._stored is not None:
            check(self._stored.keys() == self.allowed, "Prepared source set changed")
        check(self.more.keys() <= self.allowed, "Unavailable context source")
        self.encoder = None
        self.view = None
        self.db = None
        self.keys = tuple(self.docs)
        self.method = "bm25_e5" if hybrid else "bm25"
        if hybrid:
            check(
                all(p.is_file() and not p.is_symlink() for p in (WIKI, INDEX, PLAYERS)),
                "Prepare all three local vector files before choosing hybrid search",
            )
            self.encoder = Encoder(Settings().cache)
            self.view = load_view(self.pack, self.encoder, self.docs)
        else:
            db = sqlite3.connect(":memory:")
            with db:
                db.execute("CREATE VIRTUAL TABLE docs USING fts5(t,tokenize='porter unicode61')")
                db.executemany(
                    "INSERT INTO docs VALUES(?)", ((self.docs[k]["text"],) for k in self.keys)
                )
                db.execute("INSERT INTO docs(docs) VALUES('optimize')")
            db.execute("PRAGMA query_only=ON")
            self.db = db

    def close(self):
        if self.view is not None:
            self.view.close()
        if self.db is not None:
            self.db.close()

    def available(self, challenged=()):
        blocked = set(challenged)
        if self.reviews:
            blocked.update(self.reviews().excluded)
        return self.allowed.difference(blocked)

    def candidates(self, text, excluded, limit):
        if self.view is not None:
            return lookup(self.view, self.encoder, text, [], excluded=excluded, limit=limit)[
                "literal"
            ]
        terms = expression([text])
        if not terms:
            return []
        results = []
        cursor = self.db.execute(
            "SELECT rowid FROM docs WHERE docs MATCH ? ORDER BY bm25(docs),rowid", (terms,)
        )
        try:
            for (index,) in cursor:
                key = self.keys[index - 1]
                if key not in excluded:
                    results.append(key)
                if len(results) == limit:
                    break
        finally:
            cursor.close()
        return results

    def search(self, request: Search, available) -> RecordSet:
        permitted = self.allowed.intersection(available)
        if request.app and request.app not in self.apps:
            raise ValueError("Unknown app in this edition")
        scoped = {
            k
            for k in self.keys
            if (request.role is None or self.docs[k]["role"] == request.role)
            and (request.app is None or self.docs[k]["app"] == request.app)
            and (request.genre is None or self.docs[k]["genre"] == request.genre)
            and (not request.with_context or k in self.more)
        }
        allowed = scoped & permitted
        order = []
        if allowed and self.view is not None:
            # The study formed a 16-item pool, then screened its text. Removing all
            # screened items from the two individual rankings alters rank fusion.
            # Explicit narrowings and project withdrawals still apply before ranking.
            excluded = (self.docs.keys() - scoped) | (self.allowed - permitted)
            pool = self.candidates(request.question, excluded, 16)
            order = [key for key in pool if key in allowed][: request.limit]
        elif allowed:
            order = self.candidates(request.question, self.docs.keys() - allowed, request.limit)
        return RecordSet(
            dataset=REVISION,
            method=self.method,
            index_size=len(self.keys),
            eligible=len(allowed),
            candidates=[self.card(k) for k in order],
        )

    def item(self, key):
        check(key in self.allowed, "Missing or unavailable source")
        if self._stored is not None:
            return self._stored[key]
        return note_record(self.pack, key), self.pack.sources[self.pack.notes[key].source].channel

    def _material(self, key):
        item, channel = self.item(key)
        supplement = self.more.get(key)
        grade = self.grades.get(key)
        stamp = digest(["funatlas-case-1", item, supplement, grade])
        summary = Card(
            source=Locator(key=key, receipt=stamp),
            role=self.docs[key]["role"],
            channel=channel,
            game=item["title"],
            app=item["app"],
            date=item["scope"].split(" • ")[-1],
            statement=item["claim"],
            scope=supplement["scope"] if supplement else None,
            supplement=supplement["kind"] if supplement else None,
            attribution=item["attribution"],
        )
        return summary, item, supplement, grade

    def card(self, key):
        return self._material(key)[0]

    def open(self, source: Inspect | Locator, available) -> Opened:
        check(source.key in available, "Unknown or withdrawn source")
        card, item, supplement, grade = self._material(source.key)
        check(source.receipt is None or card.source.receipt == source.receipt, "Stale citation")
        return Opened(
            **card.model_dump(),
            dataset=REVISION,
            limitation=item["limit"],
            link=item["url"],
            document=item["document"],
            original_span=item["span"],
            review=grade,
            context=supplement,
        )
