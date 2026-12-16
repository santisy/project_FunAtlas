"""Append checked field observations without rewriting any older game, note or source."""

from collections import defaultdict
from dataclasses import replace
from datetime import UTC, datetime
from hashlib import sha256
from itertools import chain
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, TypeAdapter, model_validator

from ..steam import AppId
from .catalog import BUNDLE
from .cohorts import restore
from .depth import current_pack
from .pack import Pack, rows
from .records import Note, Screening, Transition, ViewLink
from .sources import Digest, Game, Key, Record, Source, Span

FIELD = BUNDLE.parent / "field"
EXPANDED = "deckbuilding-v04"
SCREENING = TypeAdapter(dict[Key, Screening])


class Edition(Record):
    version: Literal["deckbuilding-v04"]
    base: Digest
    cutoff: datetime
    count: int = Field(gt=0)
    observations_sha256: Digest
    screening_sha256: Digest | None = Field(default=None, exclude_if=lambda x: x is None)
    rules_sha256: Digest | None = None
    rules: int = Field(default=0, ge=0)
    catalog_sha256: Digest | None = None
    taxonomy_sha256: Digest | None = None
    views_sha256: Digest | None = None
    views: int = Field(default=0, ge=0)
    timeline_sha256: Digest | None = Field(default=None, exclude_if=lambda x: x is None)
    timeline: int = Field(default=0, ge=0, exclude_if=lambda x: not x)

    @model_validator(mode="after")
    def dated(self) -> Self:
        if bool(self.timeline_sha256) != bool(self.timeline):
            raise ValueError("Incomplete change timeline")
        if bool(self.rules_sha256) != bool(self.rules) or self.rules > self.count:
            raise ValueError("Missing or invalid rules index")
        if bool(self.catalog_sha256) != bool(self.taxonomy_sha256):
            raise ValueError("Incomplete catalog extension")
        if self.cutoff.tzinfo is None or bool(self.views) != bool(self.views_sha256):
            raise ValueError("Missing snapshot timezone or incomplete perspective index")
        return self


class Observation(Record):
    """The note key is stable across reordering. Its source and scope must agree."""

    app: AppId
    source: Source
    note: Note
    transition: Transition | None = None
    sample: str = Field(pattern=r"^(?:wiki|patch|discussion|(?:en|zh)-(?:recent-)?(?:up|down))$")

    @model_validator(mode="after")
    def bound(self) -> Self:
        n, s, t = self.note, self.source, self.transition
        if (
            n.source != s.key
            or n.key != f"{s.key}-{n.span.sha256[:10]}"
            or s.sha256 != n.digest
            or n.span.end > s.nbytes
            or s.channel == "listing"
            or (s.channel == "announcement") != (n.kind == "change")
            or (s.channel == "announcement") != (self.sample == "patch")
            or (s.channel == "wiki") != (self.sample == "wiki")
            or (s.channel == "wiki") != (n.kind == "rule")
            or (s.channel == "discussion") != (self.sample == "discussion")
        ):
            raise ValueError("Incorrect field observation binding")
        if s.channel == "announcement":
            if (
                not t
                or t.note != n.key
                or t.effect != n.statement
                or t.when != n.version
                or not s.created
                or n.version != f"Announcement {datetime.fromtimestamp(s.created, UTC).date()}"
            ):
                raise ValueError("Missing or incompatible historical change")
        elif s.wiki:
            if t or n.experience or s.wiki.app != self.app:
                raise ValueError("An article rule cannot express a player or developer viewpoint")
        elif t or not n.experience or not n.statement.startswith("One player "):
            raise ValueError("Player observations must remain attributed")
        if s.channel == "review" and (
            (s.language == "english") != self.sample.startswith("en-")
            or (s.recommended is not None and s.recommended != self.sample.endswith("-up"))
        ):
            raise ValueError("Wrong language or recommendation stratum")
        return self


def load_views(pack: Pack, delta: Path, manifest: Edition) -> tuple[ViewLink, ...]:
    if not manifest.views_sha256:
        return ()
    path = delta / "views.jsonl"
    if sha256(path.read_bytes()).hexdigest() != manifest.views_sha256:
        raise ValueError("Perspective index digest mismatch")
    views = tuple(rows(path, ViewLink))
    seen: set[str] = set()
    for link in views:
        left, right = link.positive, link.negative
        if left not in pack.notes or right not in pack.notes:
            raise ValueError("Expected two checked notes")
        a, b = pack.notes[left], pack.notes[right]
        sa, sb = pack.sources[a.source], pack.sources[b.source]
        if (
            not a.experience
            or not b.experience
            or a.experience.stance != "positive"
            or b.experience.stance != "negative"
            or pack.apps[left] != pack.apps[right]
            or a.digest == b.digest
            or {left, right} & seen
            or sa.channel != sb.channel
            or sa.early_access != sb.early_access
            or (
                sa.discussion
                and sb.discussion
                and (sa.discussion.site, sa.discussion.thread)
                != (sb.discussion.site, sb.discussion.thread)
            )
        ):
            raise ValueError("Ambiguous, repeated or out-of-scope perspectives")
        seen.update((left, right))
    if (
        len(views) != manifest.views
        or sha256(path.read_bytes()).hexdigest() != manifest.views_sha256
    ):
        raise ValueError("Incomplete or changing perspective index")
    return views


def load_screening(path: Path, expected: Digest | None) -> dict[str, Screening]:
    """Older development snapshots precede publication and have no review index."""
    if not expected:
        if path.exists():
            raise ValueError("Unbound screening index")
        return {}
    data = path.read_bytes()
    if sha256(data).hexdigest() != expected:
        raise ValueError("Wrong screening index digest")
    values = SCREENING.validate_json(data)
    if SCREENING.dump_json(values) + b"\n" != data:
        raise ValueError("Noncanonical or duplicate screening record")
    return values


def expanded_pack(delta: Path = FIELD) -> Pack:
    base = current_pack()
    metadata = (delta / "manifest.json").read_bytes()
    manifest = Edition.model_validate_json(metadata)
    observations = delta / "observations.jsonl"
    screening = load_screening(delta / "screening.json", manifest.screening_sha256)
    if manifest.screening_sha256 and len(screening) != manifest.count - manifest.rules:
        raise ValueError("Incomplete screening index")
    if (
        manifest.base != base.revision
        or manifest.cutoff < base.plan.cutoff
        or sha256(observations.read_bytes()).hexdigest() != manifest.observations_sha256
    ):
        raise ValueError("Wrong base, cutoff or observations digest")
    if manifest.catalog_sha256 and manifest.taxonomy_sha256:
        base = restore(base, delta, manifest.catalog_sha256, manifest.taxonomy_sha256)
    games, sources = base.games.copy(), base.sources.copy()
    notes, changes, apps = base.notes.copy(), base.changes.copy(), base.apps.copy()
    anchors = {app: list(keys) for app, keys in base.anchors.items()}
    spans: dict[str, list[Span]] = defaultdict(list)
    posts: set[str] = set()
    fragments: set[str] = set()
    for old in base.notes.values():
        spans[old.digest].append(old.span)
        fragments.add(old.span.sha256)
    rules = delta / "rules.jsonl"
    if manifest.rules_sha256 and sha256(rules.read_bytes()).hexdigest() != manifest.rules_sha256:
        raise ValueError("Wrong rules digest")
    extra = rows(rules, Observation) if manifest.rules_sha256 else ()
    seen_rules = 0
    for is_rule, row in chain(
        ((False, r) for r in rows(observations, Observation)), ((True, r) for r in extra)
    ):
        n, s, app = row.note, row.source, row.app
        if not is_rule and manifest.screening_sha256:
            check = screening.get(n.key)
            if (
                not check
                or check.stage == "backfill"
                or check.sample != row.sample
                or (check.stage == "forum") != (s.channel == "discussion")
                or (
                    n.experience
                    and (check.appraisal_disputed or check.appraisal_unsupported)
                    and n.experience.stance != "unassessed"
                )
            ):
                raise ValueError("Mismatched public screening record")
        if app not in base.catalog:
            raise ValueError("A field record needs a released catalog game")
        if (s.wiki is not None) != is_rule:
            raise ValueError("Keep article adaptations in the separate rules file")
        if s.wiki:
            seen_rules += 1
            if (
                s.wiki.genre != base.genres.get(app, "deckbuilder")
                or s.wiki.game != base.catalog[app].title
            ):
                raise ValueError("Wrong Wikipedia attribution")
        if app not in games:
            title = base.catalog[app].title
            games[app] = Game(
                app_id=app,
                key=f"g{app}",
                name=title,
                alias=title[:50],
                news_before=manifest.cutoff.date(),
            )
        if (
            s.game != games[app].key
            or not s.key.startswith(s.game + "-")
            or (s.key in sources and sources[s.key] != s)
            or (s.updated or s.created or 0) > manifest.cutoff.timestamp()
            or n.key in apps
            or n.key in base.studies
            or (n.experience and n.experience.review == "verified")
            or n.span.sha256 in fragments
            or (s.discussion and s.discussion.url in posts)
            or not set(n.topics) <= base.topics.keys()
        ):
            raise ValueError(f"Conflicting or out-of-window field record {n.key}")
        if spans[s.sha256] and (
            s.channel not in {"announcement", "wiki"}
            or any(n.span.start < x.end and x.start < n.span.end for x in spans[s.sha256])
        ):
            raise ValueError("Player source reused or patch excerpt overlaps an existing note")
        spans[s.sha256].append(n.span)
        fragments.add(n.span.sha256)
        if s.discussion:
            posts.add(s.discussion.url)
        sources[s.key] = s
        notes[n.key] = n
        if row.transition:
            changes[n.key] = row.transition
        apps[n.key] = app
        anchors.setdefault(app, []).append(n.key)
    if (
        len(notes) - len(base.notes) != manifest.count
        or seen_rules != manifest.rules
        or (
            manifest.rules_sha256
            and sha256(rules.read_bytes()).hexdigest() != manifest.rules_sha256
        )
        or sha256(observations.read_bytes()).hexdigest() != manifest.observations_sha256
    ):
        raise ValueError("Missing or changing field observation rows")
    plan = base.plan.model_copy(
        update={
            "pack": EXPANDED,
            "games": list(games.values()),
            "cutoff": manifest.cutoff,
            "reviews_per_language": 300,
            "announcements_per_game": 60,
        }
    )
    pack = replace(
        base,
        revision=sha256(metadata).hexdigest(),
        plan=type(plan).model_validate(plan.model_dump()),
        games=games,
        sources=sources,
        notes=notes,
        changes=changes,
        apps=apps,
        anchors=anchors,
        screening=screening,
        genres=base.genres or {app: "deckbuilder" for app in base.catalog},
    )
    from .timeline import load_links

    return replace(
        pack,
        views=load_views(pack, delta, manifest),
        timeline=load_links(pack, delta, manifest.timeline, manifest.timeline_sha256),
    )
