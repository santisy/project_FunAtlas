"""Find source leads, with the same filters on text and vector candidates."""

from typing import Annotated, Literal, Self

from pydantic import Field, StringConstraints, model_validator

from ..steam import AppId
from .discovery import Citation, Kind, cite
from .genres import Genre
from .names import normalize
from .pack import Pack
from .records import Operator, Phase
from .retrieval import STOP, evidence_apps, fuse, interleave, rank, validate_genre
from .revision_types import ReviewState, snapshot
from .service import Library
from .sources import Digest, Key, Record

Query = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=2, max_length=600, pattern=r"^[^\x00-\x1f\x7f]+$"
    ),
]
GENERIC = {
    "compare",
    "contrast",
    "between",
    "versus",
    "vs",
    "difference",
    "differences",
    "current",
    "patch",
    "notes",
    "change",
    "changes",
    "version",
    "latest",
    "show",
    "list",
    "know",
    "please",
    "tell",
    "every",
    "find",
    "any",
    "evidence",
    "example",
    "examples",
    "available",
    "history",
    "mechanics",
    "player",
    "reviews",
    "say",
    "about",
    "think",
    "said",
    "rules",
    "has",
    "facts",
}


class Filter(Record):
    query: Query
    match: Literal["anchored", "semantic"] = "anchored"
    app: AppId | None = Field(default=None, strict=True)
    topic: Key | None = None
    kind: Kind | None = None
    phase: Phase | None = None
    operator: Operator | None = None
    limit: int = Field(default=5, strict=True, ge=1, le=8)

    @model_validator(mode="after")
    def compatible(self) -> Self:
        if (self.phase or self.operator) and self.kind not in {None, "change"}:
            raise ValueError("Phase and operator apply only to dated changes")
        return self


class Examples(Record):
    edition: Digest
    match: Literal["anchored", "semantic"]
    apps: list[int]
    no_match: list[int]
    results: list[Citation]
    guidance: str


def scope(pack: Pack, query: str, app: int | None, topic: str | None) -> list[int]:
    if topic is not None and topic not in pack.topics:
        raise ValueError("Unknown topic. Use browse_games for available topics.")
    names = pack.names.match(query)
    if app is not None and names and names != [app]:
        raise ValueError("App and title disagree. Search one game at a time or omit the app.")
    if len(names) > 2:
        raise ValueError("Compare at most two games at a time.")
    return [app] if app is not None else names


def subject(pack: Pack, query: str, apps: list[int]) -> str:
    # Title words would otherwise dominate every result for a named game.
    text = " " + normalize(query) + " "
    names = set()
    for app in apps:
        if app in pack.catalog:
            names.add(normalize(pack.catalog[app].title))
        if app in pack.games:
            names.update((normalize(pack.games[app].alias), normalize(pack.games[app].name)))
    for name in sorted(names, key=lambda s: (-len(s), s)):
        text = text.replace(" " + name + " ", " ")
    return " ".join(t for t in text.split() if t not in STOP and t not in GENERIC and len(t) > 1)


def find(
    lib: Library,
    filters: Filter,
    *,
    genre: Genre | None = None,
    reviews: ReviewState | None = None,
    across_genres: bool = False,
) -> Examples:
    p = lib.pack
    reviews = reviews or snapshot(lib)
    apps = scope(p, filters.query, filters.app, filters.topic)
    validate_genre(p, genre, apps)
    if filters.limit < len(apps):
        raise ValueError("Allow at least one result per named game")
    term = subject(p, filters.query, apps)
    if across_genres and (genre or apps or not term):
        raise ValueError("Compare genres using search terms without a game or genre filter")
    semantic = filters.match == "semantic"
    if semantic:
        if not lib.encoder:
            raise ValueError("Semantic search requires a vector edition. Use anchored matching.")
        # Keep the user's exact phrasing for the encoder. AppID filters still precede ranking.
        term = filters.query
    groups = []
    missing = []
    targets: list[int | None] = [*apps] or [None]
    with lib.read() as conn:
        for app in targets:
            base = dict(
                edition=lib.edition,
                app=app,
                topic=filters.topic,
                kind=filters.kind,
                phase=filters.phase,
                op=filters.operator,
            )
            if not term:
                if app is None and not any(
                    (filters.topic, filters.phase, filters.operator, filters.kind, genre)
                ):
                    keys = []
                else:
                    allowed = evidence_apps(p, [genre]) if genre else None
                    rows = conn.execute(
                        """SELECT key FROM atlas_unit
                        WHERE edition=%(edition)s AND app IS NOT NULL
                        AND key<>ALL(%(excluded)s::text[])
                        AND (%(app)s::bigint IS NULL OR app=%(app)s)
                        AND (%(allowed)s::bigint[] IS NULL OR app=ANY(%(allowed)s))
                        AND (%(topic)s::text IS NULL OR %(topic)s=ANY(topics))
                        AND (%(phase)s::text IS NULL OR phase=%(phase)s)
                        AND (%(op)s::text IS NULL OR op=%(op)s)
                        AND (%(kind)s::text IS NULL OR kind=%(kind)s)
                        ORDER BY (kind='lead'),(kind<>'change'),key LIMIT %(limit)s""",
                        {
                            **base,
                            "limit": filters.limit,
                            "allowed": allowed,
                            "excluded": reviews.excluded,
                        },
                    ).fetchall()
                    keys = [r["key"] for r in rows]
            else:
                result = rank(
                    conn,
                    lib,
                    term,
                    apps=[app] if app is not None else None,
                    genres=[genre] if genre else [],
                    balanced=across_genres,
                    excluded=reviews.excluded,
                    topic=filters.topic,
                    phase=filters.phase,
                    operator=filters.operator,
                    kind=filters.kind,
                    study=False,
                    mode="vector" if semantic else "hybrid",
                )
                # The default requires at least one lexical hit. Semantic-only exploration is explicit.
                lex = set(result.lexical)
                keys = (
                    result.vector
                    if semantic
                    else [k for k in fuse(result.lexical, result.vector) if k in lex]
                )
                if across_genres:
                    keys = interleave(p, keys)
            if not keys and app is not None:
                missing.append(app)
            groups.append(keys)
    ordered = [g[i] for i in range(filters.limit) for g in groups if len(g) > i]
    return Examples(
        edition=lib.edition,
        match=filters.match,
        apps=apps,
        no_match=missing,
        results=[cite(p, k) for k in ordered[: filters.limit]],
        guidance=(
            "Nearest neighbors may share no words with the question. Verify relevance first. "
            if semantic
            else "Term matches only. "
        )
        + "Read the cited statement and its limit. A historical change cannot confirm the present build. A reported experience cannot establish prevalence. Unmatched titles or terms may fall outside this edition. Use browse_games for exact AppIDs.",
    )
