"""Find contrasting responses to a specific decision without presenting a population vote."""

import re
from collections import Counter
from typing import Annotated

from pydantic import Field

from ..steam import AppId
from .discovery import Evidence, Text, describe
from .genres import Genre
from .pack import Pack
from .records import ViewLink
from .sources import Digest, Key, Record

WORDS = re.compile(r"[a-z0-9]+")
STOP = frozenset(
    [
        "a",
        "an",
        "and",
        "at",
        "for",
        "from",
        "in",
        "of",
        "on",
        "or",
        "the",
        "to",
        "one",
        "player",
        "why",
        "with",
        "how",
        "is",
        "does",
    ]
)


class ViewQuery(Record):
    genre: Genre | None = None
    query: Text | None = None
    app: AppId | None = None
    topic: Key | None = None
    limit: Annotated[int, Field(ge=1, le=6, strict=True)] = 3
    offset: Annotated[int, Field(ge=0, le=1_000_000, strict=True)] = 0


class Comparison(Record):
    app: AppId
    game: str
    mechanic: str
    positive: Evidence
    negative: Evidence


class ViewPage(Record):
    edition: Digest
    total: int
    next_offset: int | None
    comparisons: list[Comparison]
    scope: str


def words(text: str) -> set[str]:
    return {
        w.removesuffix("s") if len(w) > 4 else w
        for w in WORDS.findall(text.casefold())
        if w not in STOP
    }


def rank(pack: Pack, filters: ViewQuery) -> list[ViewLink]:
    if filters.app is not None and filters.app not in pack.catalog:
        raise ValueError("Unknown game")
    if filters.topic and filters.topic not in pack.topics:
        raise ValueError("Unknown topic")
    query = words(filters.query or "")
    if filters.query and not query:
        raise ValueError("Enter a short title or a mechanic")
    candidates = []
    frequencies: Counter[str] = Counter()
    for link in pack.views:
        app = pack.apps[link.positive]
        if filters.genre and pack.genres.get(app) != filters.genre:
            continue
        if filters.app and app != filters.app:
            continue
        p, n = pack.notes[link.positive], pack.notes[link.negative]
        if filters.topic and filters.topic not in p.topics + n.topics:
            continue
        title = pack.catalog[app].title
        subject = words(link.mechanic + " " + title)
        shared = words(p.statement) & words(n.statement)
        matches = query & (subject | words(p.statement) | words(n.statement))
        if query and not matches:
            continue
        score = len(matches) + 2 * len(query & subject) + len(query & shared)
        # For equally relevant pairs prefer the first record of a different title.
        tie = frequencies[title]
        frequencies[title] += 1
        candidates.append((-score, tie, title.casefold(), link.positive, link))
    return [v for *_, v in sorted(candidates)]


def compare_views(
    pack: Pack, edition: str, filters: ViewQuery, *, excluded: tuple[str, ...] = ()
) -> ViewPage:
    hidden = set(excluded)
    matches = [
        link
        for link in rank(pack, filters)
        if link.positive not in hidden and link.negative not in hidden
    ]
    stop = filters.offset + filters.limit
    pairs = []
    for link in matches[filters.offset : stop]:
        left, right = describe(pack, edition, [link.positive, link.negative]).records
        pairs.append(
            Comparison(
                app=left.app, game=left.game, mechanic=link.mechanic, positive=left, negative=right
            )
        )
    return ViewPage(
        edition=edition,
        total=len(matches),
        next_offset=stop if stop < len(matches) else None,
        comparisons=pairs,
        scope="These selected accounts discuss a shared mechanism in one game. The signs refer to reactions to that mechanism. People, play conditions and builds can differ. A pair cannot measure prevalence, prove causality or show what your players will prefer. Search uses English keywords.",
    )
