"""Search representations are separate from evidence roles. All filters precede ranking."""

import json
import re
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Literal

from psycopg import sql

from ..db import Conn
from .discovery import Kind
from .genres import Genre
from .names import normalize
from .pack import Pack
from .reader import Lens
from .records import Operator, Phase
from .revision_types import snapshot
from .service import Library

Mode = Literal["lexical", "vector", "hybrid"]
STOP = set(
    [
        "and",
        "all",
        "are",
        "can",
        "could",
        "did",
        "does",
        "for",
        "have",
        "how",
        "into",
        "its",
        "any",
        "the",
        "why",
        "who",
        "what",
        "was",
        "were",
        "will",
        "would",
        "this",
        "that",
        "they",
        "than",
        "their",
        "there",
        "from",
        "been",
        "about",
        "when",
        "should",
        "our",
        "your",
        "has",
        "before",
        "with",
        "some",
        "just",
        "my",
        "not",
        "need",
        "players",
        "game",
        "games",
        "player",
    ]
)
CONTEXT = set(
    [
        "card",
        "cards",
        "drawpile",
        "deck",
        "decks",
        "deckbuilding",
        "energy",
        "hand",
        "hands",
        "turn",
        "turns",
        "playthrough",
        "run",
        "runs",
        "ability",
        "abilities",
        "upgrades",
        "skills",
        "level",
        "levels",
        "teammate",
        "enemies",
        "enemy",
        "party",
        "heroes",
        "character",
        "dungeon",
        "relic",
        "relics",
        "rng",
        "reroll",
        "mana",
        "shop",
        "merchant",
        "buff",
        "trigger",
        "combo",
        "combos",
        "loot",
        "gameplay",
        "passive",
        "build",
        "builds",
        "hero",
        "attack",
        "combat",
        "quest",
        "difficulty",
    ]
)
BROAD = {
    "time",
    "cost",
    "loss",
    "death",
    "control",
    "power",
    "energy",
    "target",
    "read",
    "draw",
    "role",
    "draft",
    "trigger",
    "turn",
    "attack",
    "move",
    "roles",
    "team",
    "class",
    "route",
    "path",
    "price",
    "text",
    "luck",
    "hand",
    "random",
    "build",
    "feedback",
    "upgrade",
    "position",
    "preview",
    "queue",
    "condition",
    "grid",
    "game",
    "cap",
    "tie",
    "explanation",
    "interest",
    "repeat",
    "fees",
    "store",
    "bank",
    "buy",
    "skip",
    "party",
    "slow",
    "money",
    "save",
    "carryover",
    "characters",
    "recovery",
    "permanent",
    "restart",
    "order",
    "priority",
    "loop",
    "rolls",
}


def contains(query: str, term: str) -> bool:
    return bool(term) and (" " + term + " ") in (" " + query + " ")


def infer_view(query: str) -> Lens:
    if re.search(
        r"\b(measure|metric|retention|success|return rate|statistic|caus\w*|prove|test|log|outcome|experiment|win rate|ablation)\b",
        query,
    ):
        return "outcome"
    if re.search(
        r"\b(feel\w*|bor\w+|fun|perce\w+|frustrat\w+|enjoy\w+|confus\w*|resent|dread|satisf\w*|psycholog\w+)\b",
        query,
    ):
        return "experience"
    if re.search(
        r"\b(ui|ux|click|tap|readability|show|signal|preview|display|hover|control|tooltip|see|predict|telegraph)\b",
        query,
    ):
        return "interaction"
    return "mechanic"


@dataclass(frozen=True)
class Matches:
    studies: dict[str, int]
    topics: dict[str, int]
    grounded: bool


def cues(pack: Pack, query: str) -> Matches:
    q = normalize(query)
    context = len(set(q.split()).intersection(CONTEXT))
    patterns = set()

    def weight(terms: list[str]) -> int:
        found = {normalize(t) for t in terms if contains(q, normalize(t))}
        patterns.update(found)
        return sum(3 if " " in t else 1 for t in found)

    studies = {k: weight(s.terms) for k, s in pack.studies.items()}
    topics = {k: weight(t.terms) for k, t in pack.topics.items()}
    grounded = bool(patterns - BROAD) or (bool(patterns) and context >= 1) or context >= 2
    return Matches(studies, topics, grounded)


def fuse(*rankings: list[str], k: int = 60) -> list[str]:
    scores: defaultdict[str, float] = defaultdict(float)
    for ranking in rankings:
        for pos, item in enumerate(dict.fromkeys(ranking), 1):
            scores[item] += 1.0 / (k + pos)
    return sorted(scores, key=lambda item: (-scores[item], item))


@dataclass(frozen=True)
class Ranking:
    lexical: list[str]
    vector: list[str]
    matches: Matches
    cosine: dict[str, float]

    def study_ids(self, p: Pack, mode: Mode) -> list[str]:
        if mode == "lexical":
            return self.lexical
        if mode == "vector":
            return self.vector
        if not self.matches.grounded:
            return []
        fused = fuse(self.lexical, self.vector)

        # Phrase support breaks a conflict between lexical and semantic neighbors.
        def boost(key: str) -> float:
            s = p.studies[key]
            return (
                self.matches.studies[key] * 3
                + self.matches.topics[s.topics[0]]
                + 0.2 * sum(self.matches.topics[t] for t in s.topics[1:])
            )

        return sorted(fused, key=lambda key: 2 * fused.index(key) - boost(key))


def validate_genre(pack: Pack, genre: Genre | None, apps: Iterable[int]) -> None:
    if genre is None:
        return
    if not pack.genres:
        raise ValueError("Genre filters require the expanded edition")
    if any(pack.genres.get(app) != genre for app in apps):
        raise ValueError("The selected game or pinned source is outside the requested genre")


def evidence_apps(
    pack: Pack, genres: Sequence[Genre], apps: Sequence[int] | None = None
) -> list[int]:
    """Only IDs with actual evidence units may enter a genre search."""
    if not pack.genres:
        raise ValueError("Genre filters require the expanded edition")
    available = pack.anchors.keys() | pack.candidates.keys()
    if apps is not None:
        available.intersection_update(apps)
    return sorted(
        app
        for app in available
        if app in pack.genres and (not genres or pack.genres[app] in genres)
    )


def interleave(pack: Pack, keys: list[str]) -> list[str]:
    """Preserve within-genre rank after fusing lexical and semantic results."""
    slots: defaultdict[str, int] = defaultdict(int)

    def ordinal(key: str) -> int:
        genre = pack.genres[pack.apps[key]]
        slots[genre] += 1
        return slots[genre]

    return sorted(keys, key=ordinal)


def _ranked(query: sql.SQL, balanced: bool) -> sql.Composed:
    if not balanced:
        return query + sql.SQL(" ORDER BY s DESC,key LIMIT 40")
    # Interleave the first hit in every group, then its second hit, before the global limit.
    # The same query vector and SQL filters serve every group.
    return sql.SQL("""
        SELECT key,s FROM (
            SELECT key,s,row_number() OVER (PARTITION BY genre ORDER BY s DESC,key) AS ordinal
            FROM ({}) AS candidates
            JOIN unnest(%(apps)s::bigint[], %(labels)s::text[]) AS cohort(app,genre) USING(app)
        ) AS ranked ORDER BY ordinal,s DESC,key LIMIT 40
    """).format(query)


def rank(
    conn: Conn,
    lib: Library,
    query: str,
    *,
    apps: list[int] | None = None,
    channels: list[str] | None = None,
    genres: Sequence[Genre] = (),
    balanced: bool = False,
    excluded: Sequence[str] | None = None,
    topic: str | None = None,
    phase: Phase | None = None,
    operator: Operator | None = None,
    kind: Kind | None = None,
    mode: Mode = "hybrid",
    study: bool = True,
) -> Ranking:
    terms = list(
        dict.fromkeys(t for t in normalize(query).split() if t not in STOP and len(t) <= 48)
    )[:40]
    lexical: list[str] = []
    vector: list[str] = []
    score = {}
    matches = cues(lib.pack, query) if study else Matches({}, {}, False)
    if genres or balanced:
        if study:
            raise ValueError("Genres apply to evidence searches")
        apps = evidence_apps(lib.pack, genres, apps)
    if apps == []:
        return Ranking([], [], matches, {})
    if excluded is None and not study:
        excluded = snapshot(lib).excluded
    labels = [lib.pack.genres[app] for app in apps or []] if balanced else []
    balanced = len(set(labels)) > 1
    params = {
        "edition": lib.edition,
        "apps": apps,
        "channels": channels,
        "labels": labels,
        "excluded": list(excluded or ()),
        "topic": topic,
        "study": study,
        "phase": phase,
        "op": operator,
        "kind": kind,
    }
    if terms and mode != "vector":
        rows = conn.execute(
            _ranked(
                sql.SQL("""WITH search AS (SELECT to_tsquery('english',%(q)s) q)
             SELECT key,app,ts_rank_cd(terms,q) AS s FROM atlas_unit CROSS JOIN search
             WHERE edition=%(edition)s AND (kind='study')=%(study)s AND terms @@ q
             AND key<>ALL(%(excluded)s::text[])
             AND (%(apps)s::bigint[] IS NULL OR app=ANY(%(apps)s))
             AND (%(channels)s::text[] IS NULL OR ref IN (
                 SELECT ref FROM atlas_source WHERE edition=%(edition)s
                 AND channel=ANY(%(channels)s)))
             AND (%(topic)s::text IS NULL OR %(topic)s=ANY(topics))
             AND (%(phase)s::text IS NULL OR phase=%(phase)s)
             AND (%(op)s::text IS NULL OR op=%(op)s)
             AND (%(kind)s::text IS NULL OR kind=%(kind)s)"""),
                balanced,
            ),
            params | {"q": " | ".join(terms)},
        ).fetchall()
        lexical = [r["key"] for r in rows]
    if lib.encoder and mode != "lexical":
        vec = json.dumps(lib.encoder.query(query))
        rows = conn.execute(
            _ranked(
                sql.SQL("""SELECT key,app,1-(embedding <=> %(vec)s::vector) AS s
             FROM atlas_unit WHERE edition=%(edition)s AND (kind='study')=%(study)s
             AND key<>ALL(%(excluded)s::text[])
             AND embedding IS NOT NULL
             AND (%(apps)s::bigint[] IS NULL OR app=ANY(%(apps)s))
             AND (%(channels)s::text[] IS NULL OR ref IN (
                 SELECT ref FROM atlas_source WHERE edition=%(edition)s
                 AND channel=ANY(%(channels)s)))
             AND (%(topic)s::text IS NULL OR %(topic)s=ANY(topics))
             AND (%(phase)s::text IS NULL OR phase=%(phase)s)
             AND (%(op)s::text IS NULL OR op=%(op)s)
             AND (%(kind)s::text IS NULL OR kind=%(kind)s)"""),
                balanced,
            ),
            params | {"vec": vec},
        ).fetchall()
        score = {r["key"]: float(r["s"]) for r in rows}
        vector = list(score)
    return Ranking(lexical, vector, matches, score)
