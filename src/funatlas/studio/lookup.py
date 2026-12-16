"""Expose precise hits, scoped analogies and missing evidence as separate outcomes."""

from typing import Literal

from pydantic import Field, field_validator

from .discovery import Citation, cite
from .examples import Examples, Filter, Query, find, scope
from .genres import Genre
from .mechanics import affinity, facets
from .names import normalize
from .retrieval import interleave
from .revision_types import ReviewDisclosure, snapshot
from .service import Library
from .sources import Record


class Lookup(Filter):
    query: Query | Literal[""] = ""
    genre: Genre | None = Field(default=None, exclude_if=lambda v: v is None)
    across_genres: bool = Field(default=False, strict=True, exclude_if=lambda v: not v)
    limit: int = Field(default=5, strict=True, ge=1, le=16)

    @field_validator("query", mode="before")
    @classmethod
    def whitespace(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class Alternative(Record):
    citation: Citation
    phase: str
    operator: str
    differs: list[str]


Status = Literal["matches", "neighbors", "alternatives_only", "uncovered", "needs_scope"]


class SearchResult(Examples):
    status: Status
    related: list[Alternative]
    exact_count: int
    project: ReviewDisclosure | None = Field(default=None, exclude_if=lambda v: v is None)


def neighbors(lib: Library, filters: Lookup, apps: list[int], seen: set[str]) -> list[Alternative]:
    """Never widen title, evidence kind, topic or requested operator to make a search look full."""
    if not (filters.operator or filters.phase):
        return []
    pack = lib.pack
    rows = []
    term = normalize(filters.query)
    for key, transition in pack.changes.items():
        note = pack.notes[key]
        if key in seen or (apps and pack.apps[key] not in apps):
            continue
        if filters.genre and pack.genres.get(pack.apps[key]) != filters.genre:
            continue
        if filters.topic and filters.topic not in note.topics:
            continue
        if filters.operator and transition.operator != filters.operator:
            continue
        diffs = []
        if filters.phase and transition.phase != filters.phase:
            if not filters.operator:
                continue
            diffs.append(f"Different phase: {filters.phase} → {transition.phase}")
        if term:
            diffs.append("Text match not required")
        if not diffs:
            continue
        # An analogy can share an operation while returning a different resource.
        proximity = [{"draw", "start"}, {"play", "resolve"}, {"reward", "shop"}]
        nearby = any({filters.phase, transition.phase} <= group for group in proximity)
        change = Alternative(
            citation=cite(pack, key),
            phase=transition.phase,
            operator=transition.operator,
            differs=diffs,
        )
        rows.append(
            (len(diffs), -int(nearby), -affinity(term, note.statement, transition), key, change)
        )
    ordered = {row[-2]: row[-1] for row in sorted(rows)}
    keys = interleave(pack, list(ordered)) if filters.across_genres else list(ordered)
    return [ordered[k] for k in keys[: min(filters.limit, 4)]]


def lookup(lib: Library, filters: Lookup) -> SearchResult:
    scoped = any(
        (filters.phase, filters.operator, filters.kind, filters.topic, filters.app, filters.genre)
    )
    if not filters.query and not scoped:
        return SearchResult(
            edition=lib.edition,
            match=filters.match,
            apps=[],
            no_match=[],
            results=[],
            status="needs_scope",
            related=[],
            exact_count=0,
            guidance="Provide a search phrase or one filter such as phase, operator, topic, kind or app. To browse the catalog use browse_games.",
        )
    apps = scope(lib.pack, filters.query, filters.app, filters.topic)
    semantic = filters.match == "semantic" and bool(filters.query)
    query = filters.model_copy(update={"match": "semantic" if semantic else "anchored"})
    reviews = snapshot(lib)
    raw = find(
        lib, query, genre=filters.genre, reviews=reviews, across_genres=filters.across_genres
    )
    hits = raw.results
    if semantic and facets(filters.query):
        # The model embeds text. Mechanism overlap can break ties among the first page of neighbors.
        from .design_search import Search, sources

        if len(apps) <= 1:
            request = Search(
                query=filters.query,
                limit=filters.limit,
                app=apps[0] if apps else None,
                genre=filters.genre,
                kind=filters.kind,
                topic=filters.topic,
                phase=filters.phase,
                operator=filters.operator,
            )
            hits = [
                cite(lib.pack, row.key)
                for row in sources(
                    lib, request, reviews=reviews, across_genres=filters.across_genres
                )
            ]
    related = (
        neighbors(lib, filters, apps, {row.key for row in hits} | set(reviews.excluded))
        if filters.phase or not hits
        else []
    )
    count = 0 if semantic else len(hits)
    status: Status
    if hits and semantic:
        status = "neighbors"
        tip = "These are ranked similarities. Inspect the actual trigger, resource and scope before drawing a comparison."
    elif hits:
        status = "matches"
        tip = "These match the filters. Text retrieval, when used, requires a matching term. Check source limits."
    elif related:
        status = "alternatives_only"
        tip = "No direct match. Related entries are separate examples with different conditions or wording. Never cite them as direct matches."
    else:
        status = "uncovered"
        tip = "This edition cannot answer under those constraints. Try a broader query or ask consult_design to reason from your own rules without claiming evidence."
    if related and hits:
        tip += " Separate analogies relax the stated conditions. Verify the phase and resource."
    return SearchResult(
        **{**raw.model_dump(), "results": hits, "guidance": tip},
        related=related,
        status=status,
        exact_count=count,
        project=reviews.disclose([r.key for r in hits] + [r.citation.key for r in related]),
    )
