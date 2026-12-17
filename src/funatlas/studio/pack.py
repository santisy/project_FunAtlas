"""Reconcile the evidence graph before publishing it. Every MCP process pins one edition."""

import json
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from functools import cached_property
from hashlib import sha256
from pathlib import Path

from .catalog import BUNDLE, Listing, Topic, listings
from .names import Names
from .records import (
    ChangeLink,
    Gate,
    Lead,
    Note,
    Proposal,
    Reading,
    Screening,
    Study,
    Transition,
    ViewLink,
)
from .sources import Batch, Game, Plan, Record, Source

PARTS = (
    "plan.json",
    "catalog.jsonl",
    "topics.json",
    "facets.json",
    "readings.jsonl",
    "batches.jsonl",
    "notes.jsonl",
    "transitions.jsonl",
    "proposals.jsonl",
    "gate.jsonl",
    "studies.jsonl",
)


def edition(root: Path = BUNDLE) -> str:
    h = sha256()
    for part in PARTS:
        h.update(part.encode() + b"\0" + sha256((root / part).read_bytes()).digest())
    return h.hexdigest()


def rows[T: Record](path: Path, cls: type[T]) -> Iterable[T]:
    with path.open("rb") as stream:
        for line in stream:
            yield cls.model_validate_json(line)


def unique[T, K](items: Iterable[T], key: Callable[[T], K]) -> dict[K, T]:
    result = {}
    for item in items:
        k = key(item)
        if k in result:
            raise ValueError(f"Duplicate identifier {k}")
        result[k] = item
    return result


@dataclass(frozen=True)
class Pack:
    revision: str
    plan: Plan
    games: dict[int, Game]
    topics: dict[str, Topic]
    facets: dict[int, str]
    catalog: dict[int, Listing]
    fetched: dict[int, datetime]
    sources: dict[str, Source]
    notes: dict[str, Note]
    changes: dict[str, Transition]
    proposals: dict[str, Lead]
    studies: dict[str, Study]
    apps: dict[str, int]
    candidates: dict[int, list[str]]
    anchors: dict[int, list[str]]
    views: tuple[ViewLink, ...] = ()
    timeline: tuple[ChangeLink, ...] = ()
    genres: dict[int, str] = field(default_factory=dict)

    sampled: frozenset[int] = frozenset()
    screening: dict[str, Screening] = field(default_factory=dict)
    title_resolver: type[Names] = field(default=Names, repr=False, kw_only=True)

    @cached_property
    def names(self) -> Names:
        return self.title_resolver(self.catalog, self.games, broad=bool(self.genres))

    @cached_property
    def focus(self) -> set[int]:
        """Keep the two-source definition even when one-sided observations are available."""
        developers = {self.apps[k] for k in self.changes}
        players = {self.apps[k] for k, n in self.notes.items() if n.kind not in {"rule", "change"}}
        return developers & players

    @cached_property
    def player_details(self) -> dict[str, frozenset[str]]:
        """Optional spans are local to a single account. Keep unfilled fields absent."""
        conditions = frozenset(
            k for k, n in self.notes.items() if n.experience and n.experience.condition
        )
        responses = frozenset(
            k for k, n in self.notes.items() if n.experience and n.experience.response
        )
        return {
            "condition": conditions,
            "response": responses,
            "condition_and_response": conditions & responses,
        }

    def stats(self) -> dict[str, int]:
        return self._stats.copy()

    @cached_property
    def _stats(self) -> dict[str, int]:
        result = dict(
            catalog=len(self.catalog),
            cross_tag=sum(g.cross_tag for g in self.catalog.values()),
            catalog_cues=sum(len(g.cues) for g in self.catalog.values()),
            screened_apps=len(self.candidates),
            screened_units=len(self.proposals),
            focus=len(self.focus),
            sources=len(self.sources),
            anchors=len(self.notes),
            changes=len(self.changes),
            player_notes=sum(n.kind not in {"rule", "change"} for n in self.notes.values()),
            studies=len(self.studies),
            topics=len(self.topics),
        )

        if self.plan.pack == "deckbuilding-v04":
            channels = Counter(self.sources[n.source].channel for n in self.notes.values())
            result.update(
                genres=len(set(self.genres.values())),
                sampled_casual=len(self.sampled),
                wiki_rules=channels["wiki"],
                wiki_titles=len({self.apps[k] for k, n in self.notes.items() if n.kind == "rule"}),
                titles_with_notes=len(self.anchors),
                titles_with_evidence=len(set(self.apps.values())),
                catalog_only=len(self.catalog) - len(set(self.apps.values())),
                steam_reviews=channels["review"],
                discussion_notes=channels["discussion"],
                discussion_titles=len(
                    {
                        self.apps[k]
                        for k, n in self.notes.items()
                        if self.sources[n.source].discussion
                    }
                ),
                structured_experiences=sum(n.experience is not None for n in self.notes.values()),
                paired_views=len(self.views),
                paired_titles=len({self.apps[p.positive] for p in self.views}),
                change_links=len(self.timeline),
                linked_titles=len({self.apps[p.change] for p in self.timeline}),
            )
        return result

    @cached_property
    def coverage_by_genre(self) -> dict[str, dict[str, int]]:
        """Count titles and source records separately, including the zero-note tail."""
        coverage: dict[str, dict[str, int]] = {}
        year = self.plan.cutoff.astimezone(UTC).year
        start = datetime(year, 1, 1, tzinfo=UTC).timestamp()
        end = self.plan.cutoff.timestamp()
        for genre in sorted(set(self.genres.values())):
            apps = {app for app, group in self.genres.items() if group == genre}
            channels: Counter[str] = Counter()
            player_notes: Counter[int] = Counter()
            detailed: Counter[int] = Counter()
            conditions = responses = 0
            recent: Counter[int] = Counter()
            languages: Counter[str] = Counter()
            early_access = demos = 0
            for app in apps:
                for key in self.anchors.get(app, ()):
                    source = self.sources[self.notes[key].source]
                    channel = source.channel
                    channels[channel] += 1
                    if channel in {"review", "discussion"}:
                        player_notes[app] += 1
                        conditions += int(key in self.player_details["condition"])
                        responses += int(key in self.player_details["response"])
                        if key in self.player_details["condition_and_response"]:
                            detailed[app] += 1
                        if source.created and start <= source.created <= end:
                            recent[app] += 1
                    if channel == "review":
                        languages[source.language] += 1
                        early_access += int(source.early_access is True)
                    elif source.discussion and source.discussion.build == "demo_or_prototype":
                        demos += 1
            coverage[genre] = {
                "catalog": len(apps),
                "with_notes": sum(bool(self.anchors.get(app)) for app in apps),
                "with_players": len(player_notes),
                "with_ten_or_more_player_notes": sum(n >= 10 for n in player_notes.values()),
                "both": len(apps & self.focus),
                "players": player_notes.total(),
                "accounts_with_condition": conditions,
                "accounts_with_response": responses,
                "accounts_with_condition_and_response": detailed.total(),
                "games_with_condition_and_response": len(detailed),
                "cutoff_year": year,
                "players_in_cutoff_year": recent.total(),
                "with_players_in_cutoff_year": len(recent),
                "reviews": channels["review"],
                "reviews_english": languages["english"],
                "reviews_schinese": languages["schinese"],
                "reviews_early_access": early_access,
                "discussions": channels["discussion"],
                "discussions_demo_or_prototype": demos,
                "changes": channels["announcement"],
                "rules": channels["wiki"],
            }
        return coverage

    def listing(self, key: str) -> Listing:
        return self.catalog[self.apps[key]]


def sources_for(root: Path, plan: Plan) -> dict[str, Source]:
    games = {g.key: g for g in plan.games}
    index: dict[str, Source] = {}
    pending = {
        (game, channel)
        for game in games
        for channel in ["listing", "announcement", *plan.languages]
    }
    for page in rows(root / "batches.jsonl", Batch):
        if (page.game, page.stream) not in pending:
            raise ValueError("Unexpected or duplicate source batch")
        pending.remove((page.game, page.stream))
        maximum = {"listing": 1, "announcement": plan.announcements_per_game}.get(
            page.stream, plan.reviews_per_language
        )
        if page.received > maximum:
            raise ValueError("Acquisition quota exceeded")
        g = games[page.game]
        for s in page.sources:
            if (
                s.key in index
                or not s.key.startswith(g.key + "-")
                or (s.channel == "announcement" and (s.created or 0) > g.news_cutoff)
                or (s.channel == "review" and (s.updated or 0) > plan.cutoff.timestamp())
            ):
                raise ValueError("Duplicate, mismatched or out-of-window source")
            index[s.key] = s
    if pending:
        raise ValueError("Missing acquisition denominator")
    return index


def visible(root: Path, catalog: dict[int, Listing], topics: dict[str, Topic]) -> dict[str, Lead]:
    proposals = unique(rows(root / "proposals.jsonl", Proposal), lambda p: p.id)
    gates = unique(rows(root / "gate.jsonl", Gate), lambda g: g.id)
    if gates.keys() != {p.id for p in proposals.values() if p.state == "ok"}:
        raise ValueError("Every accepted proposal needs one gate result")
    published = unique(rows(root / "readings.jsonl", Reading), lambda r: r.id)
    if published.keys() != {g.id for g in gates.values() if g.visible}:
        raise ValueError("Every eligible lead needs one release decision")
    result = {}
    seen = set()
    for p in proposals.values():
        listing = catalog.get(p.app)
        if (
            not listing
            or listing.sha256 != p.source
            or p.span.end > listing.nbytes
            or (p.topic and (p.topic not in topics or p.topic not in listing.cues))
        ):
            raise ValueError("Proposal disagrees with catalog version, span or cues")
        if p.state == "ok" and gates[p.id].visible:
            if (p.source, p.span.sha256) in seen:
                raise ValueError("Repeated source fragment")
            seen.add((p.source, p.span.sha256))
            reading = published[p.id]
            if reading.statement is None:
                continue
            if reading.retag and reading.retag not in topics:
                raise ValueError("Invalid editorial topic")
            if p.topic is None or p.role is None:
                raise ValueError("Missing screening classification")
            result[p.id] = Lead(
                id=p.id,
                app=p.app,
                source=p.source,
                span=p.span,
                topic=reading.retag or p.topic,
                role=reading.role or p.role,
                statement=reading.statement,
            )
    return result


def load(root: Path = BUNDLE) -> Pack:
    revision = edition(root)
    plan = Plan.model_validate_json((root / "plan.json").read_bytes())
    games = {g.app_id: g for g in plan.games}
    topics = unique(
        (Topic.model_validate(r) for r in json.loads((root / "topics.json").read_bytes())),
        lambda t: t.id,
    )
    facets = {int(t): name for t, name in json.loads((root / "facets.json").read_bytes()).items()}
    fetched: dict[int, datetime] = {}
    catalog = {
        app: g for app, g in listings(root, fetched=fetched).items() if g.status == "released"
    }
    if not games.keys() <= catalog.keys() or any(
        not g.cues.keys() <= topics.keys() for g in catalog.values()
    ):
        raise ValueError("Catalog mismatch")
    sources = sources_for(root, plan)
    notes = unique(rows(root / "notes.jsonl", Note), lambda n: n.key)
    changes = unique(rows(root / "transitions.jsonl", Transition), lambda c: c.note)
    if changes.keys() != {n.key for n in notes.values() if n.kind == "change"}:
        raise ValueError("Transitions must refer to dated announcements only")
    by_game = {g.key: g.app_id for g in games.values()}
    anchors: dict[int, list[str]] = {}
    apps = {}
    seen = set()
    for n in notes.values():
        s = sources.get(n.source)
        if not s or (
            s.sha256 != n.digest
            or s.nbytes < n.span.end
            or not set(n.topics) <= topics.keys()
            or s.channel != ("announcement" if n.kind == "change" else "review")
            or (n.digest, n.span.sha256) in seen
        ):
            raise ValueError(f"Unbound or reused note {n.key}")
        seen.add((n.digest, n.span.sha256))
        app = by_game[s.game]
        apps[n.key] = app
        anchors.setdefault(app, []).append(n.key)
    for app in games:
        counts = Counter(notes[k].kind for k in anchors.get(app, []))
        if not counts["change"] or counts.total() == counts["change"]:
            raise ValueError("Depth requires both an announcement and a player source")
    proposals = visible(root, catalog, topics)
    candidates: dict[int, list[str]] = {}
    for p in proposals.values():
        apps[p.id] = p.app
        candidates.setdefault(p.app, []).append(p.id)
    studies = unique(rows(root / "studies.jsonl", Study), lambda s: s.id)
    for study in studies.values():
        refs = study.support + study.counter
        if (
            study.id in apps
            or not set(study.topics) <= topics.keys()
            or not set(refs) <= notes.keys()
            or len({notes[r].digest for r in refs}) < 2
        ):
            raise ValueError(f"Study requires distinct sources and known topics: {study.id}")
    if not studies or edition(root) != revision or len(apps) != len(notes) + len(proposals):
        raise ValueError("Missing studies, conflicting IDs or changed release during load")
    return Pack(
        revision,
        plan,
        games,
        topics,
        facets,
        catalog,
        fetched,
        sources,
        notes,
        changes,
        proposals,
        studies,
        apps,
        candidates,
        anchors,
    )
