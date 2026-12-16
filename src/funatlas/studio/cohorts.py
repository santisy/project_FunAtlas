"""Verified primary discovery groups and the extended, shared mechanism vocabulary."""

import json
from dataclasses import replace
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from typing import Self, cast

from pydantic import model_validator

from .catalog import Listing, Topic
from .genres import Genre
from .pack import Pack, rows, unique
from .sources import Record

# Each mechanism is available across categories. 'pressure', for example, is
# meaningful for both dinner orders and a timed first move in a matching game.
EXTENDED = {
    "goals": (
        "Objectives and score conditions",
        "objective|score target|win condition|mission|high score|goal",
    ),
    "tempo": (
        "Pacing, downtime and interruptions",
        "pacing|downtime|pause|waiting|rhythm|interruptions|flow",
    ),
    "controls": (
        "Input, movement and responsiveness",
        "controls|input delay|movement|steering|drag|click|keybind|tap",
    ),
    "precision": (
        "Timing windows and hit detection",
        "timing window|hitbox|collision|forgiveness|accuracy|on the beat",
    ),
    "pressure": (
        "Time limits and urgency",
        "time limit|countdown|timer|deadline|time pressure|patience",
    ),
    "puzzle": (
        "Solution logic, constraints and hints",
        "solution|logical deduction|match three|hint|clue|pattern|constraint|solve",
    ),
    "queue": (
        "Service order and production scheduling",
        "queue|orders|service|workflow|customers|staff|bottleneck|conveyor",
    ),
    "automation": (
        "Automatic actions and production",
        "automation|automate|auto collect|production chain|passive income|autoclicker",
    ),
    "return": (
        "Offline progress and returning to play",
        "offline progress|away time|idle rewards|catch up|returning|offline cap",
    ),
    "recovery": (
        "Retries, undo and checkpoints",
        "retry|undo|rewind|checkpoint|quick restart|continue|respawn",
    ),
}


def extra_topics() -> dict[str, Topic]:
    return {
        key: Topic(id=key, en=name, terms=terms.split("|"), scan=terms)
        for key, (name, terms) in EXTENDED.items()
    }


class Entry(Record):
    genre: Genre
    fetched: datetime
    row: Listing

    @model_validator(mode="after")
    def valid(self) -> Self:
        if (
            self.genre == "deckbuilder"
            or not self.fetched.tzinfo
            or self.row.status != "released"
            or (self.row.release or 0) > self.fetched.timestamp()
            or len(self.row.title) > 100
        ):
            raise ValueError("Expected a dated, released game from an additional genre")
        return self


class CatalogRow(Entry):
    sampled: bool


def augment(base: Pack, entries: list[CatalogRow], facets: dict[int, str]) -> Pack:
    if base.genres or base.topics.keys() & EXTENDED.keys():
        raise ValueError("Catalog was already extended")
    topics = {**base.topics, **extra_topics()}
    catalog = base.catalog.copy()
    fetched = base.fetched.copy()
    genres = dict.fromkeys(catalog, "deckbuilder")
    for entry in entries:
        app = entry.row.app
        if app in catalog or not entry.row.cues.keys() <= topics.keys():
            raise ValueError("Repeated application or unknown topic in extension")
        genres[app] = entry.genre
        catalog[app] = entry.row
        fetched[app] = entry.fetched
    for tag, label in facets.items():
        if not label.strip() or tag <= 0 or base.facets.get(tag, label) != label:
            raise ValueError("Invalid or conflicting store tag")
    return replace(
        base,
        genres=genres,
        catalog=catalog,
        topics=topics,
        fetched=fetched,
        facets={**base.facets, **facets},
        sampled=frozenset(e.row.app for e in entries if e.sampled),
    )


def assemble(base: Pack, candidates: Path, screened: Path, facets: Path | None = None) -> Pack:
    broad = unique(rows(candidates, Entry), lambda e: e.row.app)
    selected = unique(rows(screened, Entry), lambda e: e.row.app)
    if not selected or any(broad.get(a) != row for a, row in selected.items()):
        raise ValueError("The depth sample must be a nonempty, unchanged catalog subset")
    tags = {int(k): v for k, v in json.loads(facets.read_bytes()).items()} if facets else {}
    return augment(
        base,
        [CatalogRow(**entry.model_dump(), sampled=app in selected) for app, entry in broad.items()],
        tags,
    )


def _taxonomy(pack: Pack) -> bytes:
    return (
        json.dumps(
            {
                "facets": pack.facets,
                "topics": {key: pack.topics[key].model_dump() for key in EXTENDED},
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
        + b"\n"
    )


def export(pack: Pack, target: Path) -> dict[str, str]:
    if not pack.genres:
        return {}
    catalog = target / "catalog.jsonl"
    taxonomy = target / "taxonomy.json"
    taxonomy.write_bytes(_taxonomy(pack))
    with catalog.open("w") as stream:
        for app in sorted(pack.catalog):
            if pack.genres[app] != "deckbuilder":
                entry = CatalogRow(
                    genre=cast(Genre, pack.genres[app]),
                    fetched=pack.fetched[app],
                    row=pack.catalog[app],
                    sampled=app in pack.sampled,
                )
                print(entry.model_dump_json(exclude_none=True), file=stream)
    return {
        "catalog_sha256": sha256(catalog.read_bytes()).hexdigest(),
        "taxonomy_sha256": sha256(taxonomy.read_bytes()).hexdigest(),
    }


def restore(base: Pack, root: Path, catalog_sha256: str, taxonomy_sha256: str) -> Pack:
    catalog = (root / "catalog.jsonl").read_bytes()
    taxonomy = (root / "taxonomy.json").read_bytes()
    if (
        sha256(catalog).hexdigest() != catalog_sha256
        or sha256(taxonomy).hexdigest() != taxonomy_sha256
    ):
        raise ValueError("Inconsistent catalog or taxonomy")
    extended = augment(
        base,
        [CatalogRow.model_validate_json(row) for row in catalog.splitlines()],
        {int(k): v for k, v in json.loads(taxonomy)["facets"].items()},
    )
    if _taxonomy(extended) != taxonomy:
        raise ValueError("Unknown topic definitions")
    return extended
