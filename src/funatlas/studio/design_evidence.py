"""Bounded retrieval for design advice, with explicit source and game boundaries."""

import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Literal, get_args

from pydantic import Field

from .discovery import Evidence, describe
from .genres import Genre
from .names import normalize
from .pack import Pack
from .records import Experience
from .retrieval import Ranking, rank, validate_genre
from .revision_types import ReviewDisclosure, ReviewState, snapshot
from .service import Library
from .sources import Digest, Key, Record
from .wiki import WikiReference

Channel = Literal["review", "discussion", "announcement", "store", "players", "wiki"]
Intent = Literal["design", "source", "rules"]
Build = Literal["demo_or_prototype", "unverified", "early_access"]
EvidenceStatus = Literal["rules_only", "no_candidates", "uncited", "cited"]
APP = re.compile(r"\bapp[ _-]?id\s*[:=#]?\s*([0-9]{1,10})\b", re.IGNORECASE)
GENRES: tuple[Genre, ...] = get_args(Genre)


class Coverage(Record):
    """A reference search can continue, compare across, or move outside a prior genre."""

    relation: Literal["fresh", "continue", "compare", "outside"] = "fresh"
    genres: list[Genre] = Field(default_factory=list, max_length=len(GENRES))


def genre_of(pack: Pack, app: int) -> Genre | None:
    value = pack.genres.get(app)
    if value is not None and value not in GENRES:
        raise ValueError("Unknown genre in the pinned pack")
    return value


class Scope(Record):
    """An unresolved title never implicitly widens a search to the whole collection."""

    apps: list[int]
    channels: list[str]
    unresolved: list[str]
    catalog_only: list[str] = Field(default_factory=list, exclude_if=lambda v: not v)
    excluded_pins: list[Key]
    revisited: list[Key] = Field(default_factory=list, max_length=3)
    genres: list[Genre] = Field(default_factory=list)
    balanced: bool = False
    conflict: str | None = None


class Origin(Record):
    key: Key
    digest: Digest
    source: str
    language: str
    url: str
    recorded: str | None
    experience: Experience | None
    platform: Literal["steam", "itch", "lemmy", "wikipedia"]
    build: Build | None
    genre: Genre | None = None
    wiki: WikiReference | None = Field(default=None, exclude_if=lambda v: v is None)


class Grounding(Record):
    intent: Intent
    scope: Scope
    supplied: dict[str, int]
    by_genre: dict[str, int] = Field(default_factory=dict)
    origins: list[Origin]
    status: EvidenceStatus
    project: ReviewDisclosure | None = Field(default=None, exclude_if=lambda v: v is None)


def channels_for(roles: Iterable[Channel]) -> list[str]:
    return sorted(
        {c for r in roles for c in (("review", "discussion") if r == "players" else (r,))}
    )


def channel_of(pack: Pack, key: str) -> str:
    if key in pack.notes:
        return pack.sources[pack.notes[key].source].channel
    return "store"


def document(pack: Pack, key: str) -> str:
    return pack.notes[key].digest if key in pack.notes else pack.proposals[key].source


def build_of(row: Evidence) -> Build | None:
    if row.discussion:
        return row.discussion.build
    return "early_access" if row.early_access else None


def validate_pins(
    pack: Pack,
    pins: list[str],
    app: int | None,
    channel: Channel | None,
    genre: Genre | None = None,
    excluded: Sequence[str] = (),
) -> None:
    """Reject out-of-scope explicit selections before making any hosted request."""
    if len(set(pins)) != len(pins) or any(
        k not in pack.apps or (k not in pack.notes and k not in pack.proposals) for k in pins
    ):
        raise ValueError("Use distinct evidence keys in this edition")
    if set(pins).intersection(excluded):
        raise ValueError("A pinned note was excluded by the reviewed project")
    selected = [app] if app else []
    validate_genre(pack, genre, [*selected, *(pack.apps[k] for k in pins)])
    if app and any(pack.apps[k] != app for k in pins):
        raise ValueError("The pinned source belongs to a different game")
    if channel and any(channel_of(pack, k) not in channels_for([channel]) for k in pins):
        raise ValueError("The pinned source does not match the requested channel")


def _named_games(
    pack: Pack, text: str, question: str, titles: Sequence[str], fallback: bool
) -> tuple[set[int], list[str]]:
    """A planner may select a designer-named title, never introduce a new one."""
    requested = set(map(int, APP.findall(question)))
    unresolved = []
    words = f" {normalize(text)} "
    mentioned = set(pack.names.match(text))
    for title in titles:
        term = normalize(title)
        if not term or f" {term} " not in words:
            continue
        matches = {entry.app for entry in pack.names.terms.get(term, [])}
        if len(matches) != 1:
            unresolved.append(title)
        elif matches & mentioned:
            requested.update(matches)
    if fallback and not requested and not unresolved:
        named = pack.names.match(question)
        if len(named) <= 2:
            requested.update(named)
    return requested, unresolved


def _targets(
    pack: Pack, requested: set[int], genre: Genre | None, plan: Coverage, previous: Sequence[Genre]
) -> tuple[list[Genre], str | None]:
    """Explicit filters take precedence. A different named title resets an implicit scope."""
    named = {g for app in requested if (g := genre_of(pack, app))}
    if genre:
        if any(genre_of(pack, app) != genre for app in requested):
            return [genre], "A named game is outside the requested genre."
        return [genre], None
    if requested:
        return sorted(named), None
    if plan.relation == "outside":
        excluded = set(previous or plan.genres)
        if not excluded or excluded == set(GENRES):
            return [], "Name the reference genre to exclude before looking outside it."
        return sorted(set(GENRES) - excluded), None
    selected = set(plan.genres)
    if plan.relation == "continue" and not selected:
        selected.update(previous)
    if plan.relation == "compare" and len(selected) == 1:
        selected.update(previous)
        if len(selected) == 1:
            selected.clear()
    return sorted(selected), None


def scope_for(
    pack: Pack,
    *,
    designer_text: str,
    titles: Sequence[str],
    roles: Sequence[Channel],
    app: int | None,
    channel: Channel | None,
    pins: Sequence[str] = (),
    question: str = "",
    intent: Intent = "design",
    revisit: Sequence[str] = (),
    genre: Genre | None = None,
    coverage: Coverage | None = None,
    previous_genres: Sequence[Genre] = (),
) -> Scope:
    plan = coverage or Coverage()
    cross = plan.relation in {"compare", "outside"} or len(set(plan.genres)) > 1
    unresolved: list[str]
    if app is not None:
        requested, unresolved = {app}, []
    else:
        # On a scope change, mentions carried from an earlier turn must not pin the old title.
        target = [genre] if genre else plan.genres
        changed = target and previous_genres and not set(target).intersection(previous_genres)
        text = question if cross or changed else designer_text
        requested, unresolved = _named_games(
            pack, text, question, titles, intent == "source" and not cross
        )
    catalog_only = [
        pack.catalog[a].title
        for a in sorted(requested)
        if a in pack.catalog and a not in pack.anchors and a not in pack.candidates
    ]
    if cross and not genre and app is None and len(requested) == 1 and not APP.search(question):
        # A single named anchor cannot constrain a cross-genre comparison to one title.
        anchor = genre_of(pack, next(iter(requested)))
        if anchor and not previous_genres:
            previous_genres = [anchor]
        requested.clear()
    genres, conflict = _targets(pack, requested, genre, plan, previous_genres)
    if intent == "source" and not requested and not unresolved and not cross and not conflict:
        requested.update(
            pack.apps[k]
            for k in (pins or revisit)
            if not genres or pack.genres.get(pack.apps[k]) in genres
        )
        if requested and not genres:
            genres = sorted({g for a in requested if (g := genre_of(pack, a))})
    channels = channels_for([channel] if channel else roles)

    def permitted(key: str) -> bool:
        if conflict or (genres and pack.genres.get(pack.apps[key]) not in genres):
            return False
        matches = (not requested and not unresolved) or pack.apps[key] in requested
        return matches and (not channels or channel_of(pack, key) in channels)

    excluded = [k for k in pins if not permitted(k)]
    room = 3 - len(pins) + len(excluded)
    revisited = [k for k in dict.fromkeys(revisit) if k not in pins and permitted(k)]
    return Scope(
        apps=sorted(requested),
        channels=channels,
        unresolved=unresolved,
        catalog_only=catalog_only,
        excluded_pins=excluded,
        revisited=revisited[:room],
        genres=genres,
        balanced=len(genres) > 1 or (cross and not genres and not requested and not conflict),
        conflict=conflict,
    )


def combine(rankings: Sequence[Ranking]) -> dict[str, float]:
    """Weighted reciprocal ranks. Repeating a rewrite cannot outvote the original query."""
    direct: dict[str, float] = {}
    extra: dict[str, float] = {}
    for i, ranking in enumerate(rankings):
        score: defaultdict[str, float] = defaultdict(float)
        for mass, keys in [(1.0, ranking.lexical), (1.5, ranking.vector)]:
            for position, key in enumerate(keys):
                score[key] += mass / (5 + position)
        pool = direct if i == 0 else extra
        for key, value in score.items():
            pool[key] = max(pool.get(key, 0.0), value)
    return {k: direct.get(k, 0.0) + 0.5 * extra.get(k, 0.0) for k in direct.keys() | extra.keys()}


def stance(pack: Pack, key: str) -> str | None:
    note = pack.notes.get(key)
    return note.experience.stance if note and note.experience else None


def select(
    pack: Pack,
    scores: dict[str, float],
    pins: Sequence[str],
    limit: int,
    *,
    diverse: bool = True,
    balanced: bool = False,
) -> list[str]:
    """Prefer independent games, kinds and views when relevance is close."""
    chosen = list(dict.fromkeys(pins))
    games = Counter(pack.apps[k] for k in chosen)
    groups = Counter(pack.genres[pack.apps[k]] for k in chosen) if balanced else Counter()
    documents = {k: document(pack, k) for k in [*scores, *chosen]}
    repeats = Counter(documents[k] for k in chosen)
    kinds = {k: pack.notes[k].kind if k in pack.notes else "lead" for k in [*scores, *chosen]}
    seen = Counter(kinds[k] for k in chosen)
    positions = Counter(stance(pack, k) for k in chosen)
    pool = scores.keys() - set(chosen)

    def priority(key: str) -> tuple[int, float, str]:
        weight = scores[key] * (0.95 if kinds[key] == "lead" else 1.0)
        if diverse:
            weight /= (
                1
                + 0.25 * games[pack.apps[key]]
                + 0.2 * repeats[documents[key]]
                + 0.1 * seen[kinds[key]]
            )
            if (view := stance(pack, key)) in ("positive", "negative"):
                weight /= 1 + 0.15 * positions[view]
        count = groups[pack.genres[pack.apps[key]]] if balanced else 0
        return count, -weight, key

    while pool and len(chosen) < limit:
        k = min(pool, key=priority)
        chosen.append(k)
        games[pack.apps[k]] += 1
        if balanced:
            groups[pack.genres[pack.apps[k]]] += 1
        repeats[documents[k]] += 1
        seen[kinds[k]] += 1
        positions[stance(pack, k)] += 1
        pool.remove(k)
    return chosen


@dataclass(frozen=True)
class Pool:
    scope: Scope
    phrases: list[str]
    rankings: list[Ranking]
    pins: list[str]

    def candidates(self, lib: Library, *, diverse: bool = True) -> list[Evidence]:
        keys = select(
            lib.pack,
            combine(self.rankings),
            self.pins,
            10,
            diverse=diverse,
            balanced=self.scope.balanced,
        )
        return describe(lib.pack, lib.edition, keys).records


def retrieve(
    lib: Library,
    question: str,
    history: str,
    expansions: Sequence[str],
    pins: Sequence[str],
    scope: Scope,
    reviews: ReviewState | None = None,
) -> Pool:
    """Scope both lexical and semantic ranking before top-k, including follow-ups."""
    clean = " ".join(question.split())[:600]
    budget = max(0, min(240, 599 - len(clean)))
    context = " ".join(history.split())[:budget]
    direct = (context + " " + clean).strip()
    phrases = list(dict.fromkeys([direct, *expansions]))
    rankings: list[Ranking] = []
    reviews = reviews or snapshot(lib)
    if not scope.conflict and (scope.apps or not scope.unresolved):
        channels = ["catalog" if c == "store" else c for c in scope.channels]
        with lib.read() as conn:
            rankings = [
                rank(
                    conn,
                    lib,
                    q,
                    apps=scope.apps or None,
                    channels=channels or None,
                    genres=scope.genres,
                    balanced=scope.balanced,
                    excluded=reviews.excluded,
                    study=False,
                )
                for q in phrases
            ]
    included = [k for k in pins if k not in scope.excluded_pins] + scope.revisited
    if set(included).intersection(reviews.excluded):
        raise ValueError("Cannot reopen a suppressed project source")
    return Pool(scope=scope, phrases=phrases, rankings=rankings, pins=included)


def provenance(
    pack: Pack,
    scope: Scope,
    offered: Sequence[Evidence],
    keys: Sequence[str],
    intent: Intent,
    reviews: ReviewState | None = None,
) -> Grounding:
    """Link only the sources offered to the writer, using server-owned identifiers."""
    records = {e.key: e for e in offered}
    if reviews and set(records).intersection(reviews.excluded):
        raise ValueError("A suppressed project record was retrieved")
    if len(records) != len(offered) or (scope.conflict and offered):
        raise ValueError("Duplicate or incompatible candidates")
    for row in offered:
        if (
            (scope.apps and row.app not in scope.apps)
            or (scope.channels and row.source not in scope.channels)
            or (scope.genres and pack.genres.get(row.app) not in scope.genres)
        ):
            raise ValueError("Candidate outside the requested search scope")
    origins = []
    for key in keys:
        row = records[key]
        if (
            row.app != pack.apps[key]
            or row.source != channel_of(pack, key)
            or row.digest != document(pack, key)
            or (
                row.source == "wiki"
                and (not row.wiki or row.wiki != pack.sources[pack.notes[key].source].wiki)
            )
        ):
            raise ValueError("Wrong source or game for the selected key")
        origins.append(
            Origin(
                key=row.key,
                digest=row.digest,
                source=row.source,
                language=row.language,
                url=row.url,
                recorded=row.recorded,
                experience=row.experience,
                platform=row.discussion.site
                if row.discussion
                else "wikipedia"
                if row.source == "wiki"
                else "steam",
                build=build_of(row),
                genre=genre_of(pack, row.app),
                wiki=row.wiki if row.source == "wiki" else None,
            )
        )
    rules_only = intent == "rules" and not any(
        (
            offered,
            scope.apps,
            scope.unresolved,
            scope.channels,
            scope.excluded_pins,
            scope.genres,
            scope.balanced,
            scope.conflict,
        )
    )
    status: EvidenceStatus = "rules_only" if rules_only else "no_candidates"
    if offered:
        status = "cited" if origins else "uncited"
    return Grounding(
        intent=intent,
        scope=scope,
        supplied=dict(Counter(e.source for e in offered)),
        by_genre=dict(Counter(pack.genres[e.app] for e in offered if e.app in pack.genres)),
        origins=origins,
        status=status,
        project=reviews.disclose(keys) if reviews else None,
    )
