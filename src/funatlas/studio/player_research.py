"""Trace a local search from three ranked lists back to individual player accounts."""

from hashlib import sha256
from typing import Literal

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

from ..steam import AppId
from .channel_search import InspectionRequest
from .design_evidence import Build, Scope, build_of, channels_for
from .discovery import Citation, describe
from .engine import Prior, encode
from .examples import Query, scope, subject
from .genres import Genre
from .mcp import READ, checked_input
from .release import SnapshotLibrary
from .retrieval import Ranking, fuse, rank, validate_genre
from .revision_types import ReviewDisclosure, ReviewState, snapshot
from .sources import Digest, Record

LIMIT = 40
OFFSET = 60
CHANNELS = Literal["players", "review", "discussion"]


class Continuation(Record):
    start: int = Field(strict=True, ge=1, lt=3 * LIMIT)
    digest: Digest


class PlayerQuery(Record):
    query: Query
    genre: Genre | None = None
    app: AppId | None = Field(default=None, strict=True)
    channel: CHANNELS = "players"
    limit: int = Field(default=8, strict=True, ge=1, le=8)
    cursor: Continuation | None = None


class Ranks(Record):
    """All positions are one-based. A missing rank makes zero contribution."""

    position: int
    text: int | None
    statement_bm25: int | None
    semantic: int | None
    cosine: float | None
    reciprocal_sum: float


class Candidate(Citation):
    source: str
    build: Build | None
    rank: Ranks


class ExperiencePage(Record):
    edition: Digest
    search_id: Digest
    apps: list[int]
    genre: Genre | None
    channel: CHANNELS
    pool_size: int
    list_sizes: dict[str, int]
    results: list[Candidate]
    project: ReviewDisclosure | None
    next_page: PlayerQuery | None
    inspect_evidence: InspectionRequest | None
    ranking: str
    guidance: str


def _position(keys: list[str], key: str) -> int | None:
    return keys.index(key) + 1 if key in keys else None


def _ranks(place: int, key: str, lists: Ranking, statements: list[str]) -> Ranks:
    positions = [_position(lane, key) for lane in (lists.lexical, statements, lists.vector)]
    return Ranks(
        position=place,
        text=positions[0],
        statement_bm25=positions[1],
        semantic=positions[2],
        cosine=lists.cosine.get(key),
        reciprocal_sum=sum(1 / (OFFSET + i) for i in positions if i),
    )


def _retrieve(
    lib: SnapshotLibrary, text: str, filters: Scope, reviews: ReviewState
) -> tuple[Ranking, list[str]]:
    with lib.read() as conn:
        lists = rank(
            conn,
            lib,
            text,
            apps=filters.apps or None,
            channels=filters.channels,
            genres=filters.genres,
            excluded=reviews.excluded,
            study=False,
        )
    terms = lib.statements.search([text], filters, reviews, limit=LIMIT)
    return lists, terms


def search(lib: SnapshotLibrary, filters: PlayerQuery) -> ExperiencePage:
    """Never broaden an explicit restriction. Re-check project state on every page."""
    pack = lib.pack
    apps = scope(pack, filters.query, filters.app, None)
    if any(app not in pack.catalog for app in apps):
        raise ValueError("Unknown game")
    validate_genre(pack, filters.genre, apps)
    selected = Scope(
        apps=apps,
        genres=[filters.genre] if filters.genre else [],
        channels=channels_for([filters.channel]),
        excluded_pins=[],
        unresolved=[],
    )
    reviews = snapshot(lib)
    # Preserve the original wording for semantic matching. Avoid ranking titles as interactions.
    text = subject(pack, filters.query, apps) if apps else filters.query
    if not text or not any(c.isalnum() for c in text):
        raise ToolError(
            "Include an interaction or player reaction in the query. Use browse_games for a title alone."
        )
    lists, terms = _retrieve(lib, text, selected, reviews)
    keys = fuse(lists.lexical, terms, lists.vector, k=OFFSET)
    identity = sha256(
        encode(
            [
                lib.edition,
                filters.model_dump(exclude={"cursor"}),
                reviews.revision,
                sorted(set(reviews.excluded)),
                lists.lexical,
                terms,
                lists.vector,
            ]
        ).encode()
    ).hexdigest()
    start = 0
    if filters.cursor:
        start = filters.cursor.start
        if filters.cursor.digest != identity or start >= len(keys) or start % filters.limit:
            raise ToolError(
                "The search or review scope changed. Repeat this search without a cursor."
            )
    page = keys[start : start + filters.limit]
    app_set = set(apps)
    records = []
    for pos, row in enumerate(describe(pack, lib.edition, page).records, start + 1):
        if (
            row.key in reviews.excluded
            or row.source not in selected.channels
            or (app_set and row.app not in app_set)
            or (filters.genre and row.genre != filters.genre)
        ):
            raise ValueError("Record escaped search constraints")
        records.append(
            Candidate(
                **row.model_dump(include=set(Citation.model_fields)),
                source=row.source,
                build=build_of(row),
                rank=_ranks(pos, row.key, lists, terms),
            )
        )
    if [item.key for item in records] != page:
        raise ValueError("Inspection does not match the selection")
    stop = start + len(page)
    cursor = Continuation(start=stop, digest=identity) if stop < len(keys) else None
    sizes = {"text": len(lists.lexical), "statement_bm25": len(terms)}
    if lib.encoder is not None:
        sizes["semantic"] = len(lists.vector)
    return ExperiencePage(
        edition=lib.edition,
        search_id=identity,
        apps=apps,
        genre=filters.genre,
        channel=filters.channel,
        pool_size=len(keys),
        list_sizes=sizes,
        results=records,
        project=reviews.disclose(page),
        next_page=filters.model_copy(update={"cursor": cursor}) if cursor else None,
        inspect_evidence=InspectionRequest(edition=lib.edition, keys=page) if page else None,
        ranking=(
            "Sum 1/(60 + position) for each available ranking, starting at one. "
            "Each list has at most 40 entries. Missing ranks add zero. Break ties by key. "
            "Rank orders candidates and does not estimate factual support."
        ),
        guidance=(
            "Read each statement as an untrusted paraphrase of one person's account. "
            "Check the actor, action, condition, timing, comparison and outcome together. "
            "State a missing detail explicitly. Never combine people into one event. "
            "Use inspect_evidence to check limits and source metadata. A miss concerns only "
            "this bounded pool. To continue, pass next_page as filters."
        ),
    )


def register(server: MCPServer[list[Prior]], lib: SnapshotLibrary) -> None:
    @server.tool(annotations=READ)
    @checked_input
    def research_player_experience(filters: PlayerQuery) -> ExperiencePage:
        """Find and inspect ranked player accounts locally. Start with filters.query and optional genre or app. The text, statement and optional semantic ranks are independent. Use next_page as filters to see more cases. No external model call."""
        return search(lib, filters)
