"""Local player evidence search. Keep the original question, trace each search, group by source."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Literal

import numpy as np
from pydantic import Field

from ..steam import AppId
from . import examples
from .design_evidence import Scope, channels_for
from .genres import Genre
from .names import normalize
from .pack import Pack
from .release import SnapshotLibrary
from .research_plan import Plan
from .retrieval import rank, validate_genre
from .revision_types import ReviewState
from .sources import Record
from .statement_index import Matrix, documents
from .statement_search import weave

Channel = Literal["players", "review", "discussion"]


class Question(Record):
    query: examples.Query
    genre: Genre | None = None
    app: AppId | None = Field(default=None, strict=True)
    channel: Channel = "players"


def constraints(pack: Pack, question: Question) -> Scope:
    apps = examples.scope(pack, question.query, question.app, None)
    if any(app not in pack.catalog for app in apps):
        raise ValueError("Unknown game")
    validate_genre(pack, question.genre, apps)
    return Scope(
        apps=apps,
        genres=[question.genre] if question.genre else [],
        channels=channels_for([question.channel]),
        excluded_pins=[],
        unresolved=[],
    )


def independent(pack: Pack, keys: Iterable[str], *, excluding: Sequence[str] = ()) -> list[str]:
    """One slot per source, span and exact normalized rendering. This cannot identify all copies."""
    seen: set[tuple[str, str]] = set()
    result = []
    prior = set(excluding)
    for key in [*excluding, *keys]:
        note = pack.notes[key]
        tokens = {
            ("source", pack.sources[note.source].sha256),
            ("span", note.span.sha256),
            ("text", normalize(note.statement) or note.statement),
        }
        if key not in prior and seen.isdisjoint(tokens):
            result.append(key)
            seen.update(tokens)
        elif key in prior:
            seen.update(tokens)
    return result


def perspective(pack: Pack, key: str) -> str:
    view = pack.notes[key].experience
    return view.stance if view else "unassessed"


def groups(pack: Pack, pool: Sequence[str]) -> dict[str, dict[str, list[str]]]:
    """A topic can contain conflicting views of unrelated mechanics. Do not infer opposition."""
    page: dict[str, dict[str, list[str]]] = {}
    for k in pool:
        for topic in pack.notes[k].topics:
            page.setdefault(topic, {}).setdefault(perspective(pack, k), []).append(k)
    return page


def perspectives(pack: Pack, pool: Sequence[str]) -> list[str]:
    """Get one local page per high-ranking topic, rotating through reported viewpoints."""
    pages = groups(pack, pool)
    lanes = [weave(*sides.values()) for sides in pages.values()]
    return weave(*lanes) if lanes else list(pool)


@dataclass(frozen=True)
class Search:
    scope: Scope
    lanes: dict[str, list[str]]
    contextual: list[str]
    complementary: list[str]
    viewpoints: list[str]
    pool: list[str]

    def ranks(self, key: str) -> dict[str, int]:
        return {name: lst.index(key) + 1 for name, lst in self.lanes.items() if key in lst}


class Finder:
    """An immutable set of statement vectors and release metadata shared across calls."""

    def __init__(self, lib: SnapshotLibrary, matrix: Matrix):
        self.lib = lib
        self.keys = [k for k, _ in documents(lib.pack)]
        if lib.encoder is None or matrix.shape != (len(self.keys), 384):
            raise ValueError("Expected vectors for the current release")
        self.matrix = matrix
        self.index = {k: i for i, k in enumerate(self.keys)}
        self.entries = [
            (
                lib.pack.apps[k],
                lib.pack.genres.get(lib.pack.apps[k]),
                lib.pack.sources[lib.pack.notes[k].source].channel,
            )
            for k in self.keys
        ]

    def eligible(self, scope: Scope, reviews: ReviewState) -> list[int]:
        banned = set(reviews.excluded)
        return [
            i
            for i, (app, genre, channel) in enumerate(self.entries)
            if channel in scope.channels
            and (not scope.apps or app in scope.apps)
            and (not scope.genres or genre in scope.genres)
            and self.keys[i] not in banned
        ]

    def nearest(
        self, eligible: list[int], texts: Sequence[str], limit: int = 40
    ) -> list[list[str]]:
        if self.lib.encoder is None:
            raise ValueError("This edition has no vector search")
        ids = np.asarray(eligible, dtype=np.intp)
        queries = np.asarray([self.lib.encoder.query(t) for t in texts], dtype=np.float32)
        scores = self.matrix[ids] @ queries.T
        order = np.argsort(-scores, axis=0, kind="stable")
        return [[self.keys[i] for i in col] for col in ids[order[:limit]].T]

    def passage(self, scope: Scope, reviews: ReviewState, text: str) -> list[str]:
        with self.lib.read() as conn:
            return rank(
                conn,
                self.lib,
                text,
                apps=scope.apps or None,
                channels=scope.channels,
                genres=scope.genres,
                excluded=reviews.excluded,
                study=False,
                mode="vector",
            ).vector

    def find(self, question: Question, reviews: ReviewState, plan: Plan | None = None) -> Search:
        lib = self.lib
        p = lib.pack
        scope = constraints(p, question)
        subject = examples.subject(p, question.query, scope.apps) if scope.apps else question.query
        if not subject or not any(t.isalnum() for t in subject):
            raise ValueError("Supply an interaction or design question")
        allowed = self.eligible(scope, reviews)
        plain, *related = self.nearest(allowed, [subject, *(plan.probes if plan else [])])
        # The same release has a separate PostgreSQL vector per note with its game and metadata.
        rich = self.passage(scope, reviews, question.query)
        terms = lib.statements.search([subject], scope, reviews)
        lanes = {"context": rich, "statement": plain, "words": terms}
        contextual = independent(p, weave(rich, plain, terms))
        if plan is not None:
            related.append(lib.statements.search([*plan.focus, *plan.pivot], scope, reviews))
            lanes.update(dict(zip(("probe_1", "probe_2", "concepts"), related, strict=True)))
        complementary = (
            independent(p, weave(contextual, weave(*related))) if related else contextual
        )
        viewpoints = independent(p, perspectives(p, contextual[:32]))
        pool = independent(p, weave(contextual, complementary, viewpoints))
        set_allowed = set(allowed)
        if any(self.index.get(key) not in set_allowed for key in pool):
            raise ValueError("A record escaped the requested scope")
        return Search(scope, lanes, contextual, complementary, viewpoints, pool)

    def supplement(
        self, original: Search, reviews: ReviewState, gap: str, prior: Sequence[str]
    ) -> list[str]:
        """Search for one uncovered condition with the original scope. No scope from model text."""
        eligible = self.eligible(original.scope, reviews)
        rows = set(eligible)
        if any(self.index.get(k) not in rows for k in prior):
            raise ValueError("The selection changed or escaped scope")
        dense = self.nearest(eligible, [gap])[0]
        terms = self.lib.statements.search([gap], original.scope, reviews)
        return independent(self.lib.pack, weave(dense, terms), excluding=prior)
