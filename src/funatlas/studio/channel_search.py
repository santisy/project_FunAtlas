"""Use the same source channels in an agent's catalog, evidence search and consultation."""

from typing import Self

from pydantic import Field, model_validator

from .design_evidence import Channel, Scope, channels_for
from .discovery import cite
from .examples import scope, subject
from .lookup import Lookup, SearchResult, lookup
from .release import SnapshotLibrary
from .retrieval import evidence_apps, fuse, interleave, rank, validate_genre
from .revision_types import snapshot
from .service import Library
from .sources import Digest, Key, Record
from .statement_search import PLAYERS, weave


class InspectionRequest(Record):
    edition: Digest
    keys: list[Key] = Field(min_length=1, max_length=8)


class EvidencePage(SearchResult):
    """A ready-to-use request for the first eight direct or semantic results."""

    inspect_evidence: InspectionRequest | None


def with_inspection(reply: SearchResult) -> EvidencePage:
    keys = [r.key for r in reply.results[:8]]
    return EvidencePage(
        **reply.model_dump(),
        inspect_evidence=InspectionRequest(edition=reply.edition, keys=keys) if keys else None,
    )


class EvidenceQuery(Lookup):
    channel: Channel | None = Field(
        default=None,
        description="Restrict the source. Use players for both Steam reviews and discussions.",
        exclude_if=lambda v: v is None,
    )

    @model_validator(mode="after")
    def channel_compatible(self) -> Self:
        if self.channel is None:
            return self
        if (self.operator or self.phase) and self.channel != "announcement":
            raise ValueError("Only an announcement can supply a patch phase or operator")
        kind = {"store": "lead", "announcement": "change", "wiki": "rule"}
        if self.kind and (
            self.kind != kind[self.channel] if self.channel in kind else self.kind in kind.values()
        ):
            raise ValueError("Evidence kind and source channel disagree")
        return self


def search(lib: Library, filters: EvidenceQuery) -> SearchResult:
    """Constrain both indexes before ranking. Filtering a truncated top list loses rare sources."""
    if not filters.channel:
        return lookup(lib, filters)
    pack = lib.pack
    apps = scope(pack, filters.query, filters.app, filters.topic)
    if any(app not in pack.catalog for app in apps):
        raise ValueError("Unknown game")
    validate_genre(pack, filters.genre, apps)
    if filters.limit < len(apps):
        raise ValueError("Allow at least one result per named game")
    term = subject(pack, filters.query, apps)
    if filters.across_genres and (apps or filters.genre or not term):
        raise ValueError("Compare genres using search terms without a game or genre filter")
    semantic = filters.match == "semantic" and bool(filters.query)
    if semantic and not lib.encoder:
        raise ValueError("Semantic search requires a vector edition. Use anchored matching.")
    channels = ["catalog" if c == "store" else c for c in channels_for([filters.channel])]
    genres = [filters.genre] if filters.genre else []
    state = snapshot(lib)
    groups = []
    missing = []
    targets: list[int | None] = [*apps] or [None]
    with lib.read() as conn:
        for app in targets:
            selected = [app] if app is not None else None
            if term or semantic:
                found = rank(
                    conn,
                    lib,
                    filters.query if semantic else term,
                    apps=selected,
                    channels=channels,
                    genres=genres,
                    balanced=filters.across_genres,
                    excluded=state.excluded,
                    topic=filters.topic,
                    kind=filters.kind,
                    phase=filters.phase,
                    operator=filters.operator,
                    study=False,
                    mode="vector" if semantic else "hybrid",
                )
                lexical = set(found.lexical)
                keys = (
                    found.vector
                    if semantic
                    else [k for k in fuse(found.lexical, found.vector) if k in lexical]
                )
                if (
                    isinstance(lib, SnapshotLibrary)
                    and not lib.registered_dialogue
                    and not semantic
                    and not lib.encoder
                    and not apps
                    and not filters.across_genres
                    and set(channels) <= PLAYERS
                ):
                    broad = Scope(
                        apps=[], channels=channels, genres=genres, excluded_pins=[], unresolved=[]
                    )
                    statements = lib.statements.search(
                        [term], broad, state, topic=filters.topic, kind=filters.kind
                    )
                    keys = weave(statements, keys)
                if filters.across_genres:
                    keys = interleave(pack, keys)
            else:
                allowed = evidence_apps(pack, genres, selected) if genres else selected
                rows = conn.execute(
                    """SELECT u.key FROM atlas_unit u
                    JOIN atlas_source s USING(edition,ref)
                    WHERE u.edition=%(edition)s AND u.app IS NOT NULL AND u.kind<>'study'
                      AND s.channel=ANY(%(channels)s::text[])
                      AND u.key<>ALL(%(excluded)s::text[])
                      AND (%(apps)s::bigint[] IS NULL OR u.app=ANY(%(apps)s))
                      AND (%(topic)s::text IS NULL OR %(topic)s=ANY(u.topics))
                      AND (%(kind)s::text IS NULL OR u.kind=%(kind)s)
                      AND (%(phase)s::text IS NULL OR u.phase=%(phase)s)
                      AND (%(op)s::text IS NULL OR u.op=%(op)s)
                    ORDER BY u.key LIMIT %(limit)s""",
                    dict(
                        edition=lib.edition,
                        channels=channels,
                        apps=allowed,
                        excluded=state.excluded,
                        topic=filters.topic,
                        kind=filters.kind,
                        phase=filters.phase,
                        op=filters.operator,
                        limit=filters.limit,
                    ),
                ).fetchall()
                keys = [row["key"] for row in rows]
            if not keys and app is not None:
                missing.append(app)
            groups.append(keys)
    ordered = [group[i] for i in range(filters.limit) for group in groups if i < len(group)]
    shown = ordered[: filters.limit]
    tip = (
        "These are semantic neighbors. Check the trigger and conditions before using an analogy."
        if semantic
        else "Check the recorded conditions and source limits before transferring a rule."
    )
    if not shown:
        tip = "No records met the requested source and filters. Try a broader phrase or another source."
    return SearchResult(
        edition=lib.edition,
        apps=apps,
        no_match=missing,
        match="semantic" if semantic else "anchored",
        status=("neighbors" if semantic else "matches") if shown else "uncovered",
        results=[cite(pack, k) for k in shown],
        related=[],
        exact_count=0 if semantic else len(shown),
        guidance=tip,
        project=state.disclose(shown),
    )
