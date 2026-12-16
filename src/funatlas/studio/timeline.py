"""Connect dated accounts and changes without guessing when somebody played a build."""

from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Literal

from ..steam import AppId
from .discovery import Evidence, describe
from .pack import Pack, rows
from .perspectives import ViewQuery, words
from .records import ChangeLink, Relation
from .sources import Digest, Key, Record, Source

YEAR = 365 * 86400
SCOPE = (
    "Each pair concerns one game. Dates are the publication times of an unedited player review "
    "and an announcement. The played build, development intent, cause and effect are unknown. "
    "A related obstacle may have several explanations. These accounts do not measure how "
    "often players experience a problem."
)
Timing = Literal["earlier", "later"]


class ChangeQuery(ViewQuery):
    key: Key | None = None
    review_timing: Timing | None = None
    relation: Relation | None = None


class Context(Record):
    app: AppId
    game: str
    mechanic: str
    relation: Relation
    review: Evidence
    change: Evidence
    review_timing: Timing
    gap_seconds: int


class ContextPage(Record):
    edition: Digest
    total: int
    next_offset: int | None
    links: list[Context]
    scope: str


def separation(review: Source, change: Source) -> int | None:
    """Signed review minus announcement, in seconds. Exclude same-day posts and edits."""
    first, second = review.created, change.created
    if (
        review.channel != "review"
        or change.channel != "announcement"
        or review.game != change.game
        or not first
        or not second
        or review.updated != first
        or abs(first - second) > YEAR
        or datetime.fromtimestamp(first, UTC).date() == datetime.fromtimestamp(second, UTC).date()
    ):
        return None
    return first - second


def gap(pack: Pack, review: str, change: str) -> int:
    if (
        review not in pack.notes
        or change not in pack.changes
        or pack.apps[review] != pack.apps[change]
        or not pack.notes[review].experience
    ):
        raise ValueError(
            "Change context needs a player account and a dated change in the same game"
        )
    signed = separation(
        pack.sources[pack.notes[review].source], pack.sources[pack.notes[change].source]
    )
    if signed is None:
        raise ValueError("Unreliable ordering or outside the one-year window")
    return signed


def load_links(
    pack: Pack, directory: Path, count: int, checksum: str | None
) -> tuple[ChangeLink, ...]:
    if not checksum:
        return ()
    target = directory / "timeline.jsonl"
    if sha256(target.read_bytes()).hexdigest() != checksum:
        raise ValueError("Change link digest mismatch")
    links = tuple(rows(target, ChangeLink))
    used: set[str] = set()
    for link in links:
        gap(pack, link.review, link.change)
        pair = {link.review, link.change}
        if pair & used:
            raise ValueError("Reused record in change links")
        used.update(pair)
    if len(links) != count:
        raise ValueError("Missing change link")
    return links


def inspect_changes(
    pack: Pack, edition: str, filters: ChangeQuery, *, excluded: tuple[str, ...] = ()
) -> ContextPage:
    if (
        (filters.app is not None and filters.app not in pack.catalog)
        or (filters.key is not None and filters.key not in pack.apps)
        or (filters.topic is not None and filters.topic not in pack.topics)
    ):
        raise ValueError("Unknown game, evidence key or topic")
    terms = words(filters.query or "")
    if filters.query and not terms:
        raise ValueError("Use a game title or a short mechanic")
    candidates = []
    hidden = set(excluded)
    for link in pack.timeline:
        app = pack.apps[link.review]
        pair = (link.review, link.change)
        if (
            hidden.intersection(pair)
            or (filters.key and filters.key not in pair)
            or (filters.app and filters.app != app)
            or (filters.genre and pack.genres.get(app) != filters.genre)
            or (filters.relation and filters.relation != link.relation)
            or (filters.topic and not any(filters.topic in pack.notes[k].topics for k in pair))
        ):
            continue
        seconds = gap(pack, *pair)
        if filters.review_timing and (filters.review_timing == "earlier") != (seconds < 0):
            continue
        subject = words(link.mechanic + " " + pack.catalog[app].title)
        text = subject | words(" ".join(pack.notes[k].statement for k in pair))
        score = 2 * len(terms & subject) + len(terms & text)
        if terms and not score:
            continue
        candidates.append((-score, abs(seconds), link.change, link.review, seconds, link))
    stop = filters.offset + filters.limit
    found = []
    for *_, signed, selected in sorted(candidates)[filters.offset : stop]:
        review, change = describe(pack, edition, [selected.review, selected.change]).records
        found.append(
            Context(
                app=review.app,
                game=review.game,
                mechanic=selected.mechanic,
                relation=selected.relation,
                review=review,
                change=change,
                review_timing="earlier" if signed < 0 else "later",
                gap_seconds=abs(signed),
            )
        )
    return ContextPage(
        edition=edition,
        total=len(candidates),
        next_offset=stop if stop < len(candidates) else None,
        links=found,
        scope=SCOPE,
    )
