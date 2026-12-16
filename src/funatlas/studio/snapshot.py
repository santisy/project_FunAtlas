"""Read an offline, append-only projection of a verified public release.

The source ledgers stay in the checkout. Only typed, attributed observations and
their screening metadata are shipped in the wheel. A snapshot is never a live
Steam update and cannot advance a collection cursor.
"""

import gzip
import json
import zlib
from collections import Counter
from dataclasses import dataclass, replace
from hashlib import sha256
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, ValidationError, model_validator

from ..steam import AppId
from .fieldwork import FIELD, Observation, expanded_pack
from .pack import Pack
from .records import Screening
from .sources import Digest, Game, Key, Plan, Record
from .updates import HISTORY_START, Window, _check_row

BUNDLE = FIELD.parent / "v05"
# Pin the edition AND its projected bytes independently of the data files.
MANIFEST_SHA256 = "dd7e4cf42d93d004c8a320b4d31bb24d26d1c7b77139b95fae4ca5020dcacd11"
MAX_BYTES = 128 << 20
MAX_RECORD = 1 << 16
Grade = Literal["earlier", "paired", "cohort"]


class Manifest(Record):
    format: Literal["funatlas-snapshot-1"]
    reviews: Key
    news: Key
    base: Digest
    revision: Digest
    sha256: Digest
    nbytes: int = Field(gt=0, le=MAX_BYTES)
    additions: int = Field(gt=0, le=100_000)
    searchable: int = Field(gt=0)
    new_games: list[AppId] = Field(max_length=10_000)
    grades: dict[Grade, int]


class Entry(Record):
    observation: Observation
    grade: Grade
    screening: Screening | None = None

    @model_validator(mode="after")
    def consistent(self) -> Self:
        row, screen = self.observation, self.screening
        if row.source.channel == "review":
            experience = row.note.experience
            if (
                not screen
                or screen.stage != "backfill"
                or screen.assistant_checks != ("backfill-review",)
                or screen.sample != row.sample
                or not experience
                or experience.review != "model-checked"
                or (
                    (screen.appraisal_disputed or screen.appraisal_unsupported)
                    and experience.stance != "unassessed"
                )
            ):
                raise ValueError("Expected a screened historical review")
        elif (
            row.source.channel != "announcement"
            or not row.source.gid
            or not row.transition
            or row.transition.prior is not None
            or row.note.experience
            or screen
            or self.grade != "paired"
        ):
            raise ValueError("Expected a paired historical announcement")
        return self


@dataclass(frozen=True)
class Snapshot:
    pack: Pack
    manifest: Manifest
    # A pair means two independent model readings. It does not imply human verification.
    grades: dict[str, Grade]


def encode(record: Record) -> bytes:
    values = record.model_dump(mode="json", warnings="error")
    return (
        json.dumps(values, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n"
    ).encode()


def manifest(folder: Path = BUNDLE) -> Manifest:
    path = folder / "manifest.json"
    try:
        if not path.is_file() or path.is_symlink() or path.stat().st_size > 1 << 20:
            raise ValueError("Missing or invalid v0.5 snapshot manifest. Reinstall the package.")
        raw = path.read_bytes()
    except OSError:
        raise ValueError("Cannot read v0.5 snapshot manifest") from None
    if folder.resolve() == BUNDLE.resolve() and sha256(raw).hexdigest() != MANIFEST_SHA256:
        raise ValueError("Packaged snapshot does not match this release")
    try:
        doc = Manifest.model_validate_json(raw, strict=True)
    except ValidationError:
        raise ValueError("Invalid snapshot fields") from None
    if raw != encode(doc) or doc.base == doc.revision:
        raise ValueError("Noncanonical or empty snapshot")
    return doc


def _payload(folder: Path, doc: Manifest) -> bytes:
    path = folder / "observations.jsonl.gz"
    try:
        if not path.is_file() or path.is_symlink() or path.stat().st_size > MAX_BYTES:
            raise ValueError("Missing or invalid v0.5 snapshot payload. Reinstall the package.")
        with gzip.open(path, "rb") as stream:
            raw = stream.read(doc.nbytes + 1)
    except (EOFError, OSError, zlib.error):
        raise ValueError("Unreadable snapshot payload") from None
    if len(raw) != doc.nbytes or sha256(raw).hexdigest() != doc.sha256:
        raise ValueError("Snapshot size or digest changed")
    if not raw.endswith(b"\n") or raw.count(b"\n") != doc.additions:
        raise ValueError("Incomplete snapshot")
    return raw


def _project(base: Pack, doc: Manifest, raw: bytes) -> Snapshot:
    if base.revision != doc.base:
        raise ValueError("Snapshot requires its original field edition")
    games, sources, notes = base.games.copy(), base.sources.copy(), base.notes.copy()
    apps, changes, screening = base.apps.copy(), base.changes.copy(), base.screening.copy()
    anchors = {app: list(keys) for app, keys in base.anchors.items()}
    documents = {s.sha256 for s in sources.values()} | {s.sha256 for s in base.catalog.values()}
    fragments = {n.span.sha256 for n in notes.values()} | {
        p.span.sha256 for p in base.proposals.values()
    }
    gids = {int(s.gid) for s in sources.values() if s.gid}
    grades: dict[str, Grade] = {}
    for app in doc.new_games:
        if app in games or app not in base.catalog or base.catalog[app].status != "released":
            raise ValueError("Unexpected game in snapshot")
        title = base.catalog[app].title
        games[app] = Game(
            key=f"g{app}",
            app_id=app,
            name=title,
            alias=title[:50],
            news_before=base.plan.cutoff.date(),
        )
    for line in raw.split(b"\n")[:-1]:
        if len(line) > MAX_RECORD:
            raise ValueError("Oversized snapshot record")
        try:
            item = Entry.model_validate_json(line, strict=True)
        except ValidationError:
            raise ValueError("Invalid snapshot observation") from None
        if encode(item) != line + b"\n":
            raise ValueError("Noncanonical snapshot record")
        row = item.observation
        app, note, source = row.app, row.note, row.source
        if (
            app not in games
            or app not in base.catalog
            or base.catalog[app].status != "released"
            or note.key in apps
            or note.key in base.studies
            or note.span.sha256 in fragments
            or source.key in sources
            or source.sha256 in documents
            or (source.gid and (int(source.gid) <= 0 or int(source.gid) in gids))
        ):
            raise ValueError("Ineligible or repeated snapshot observation")
        channel = source.channel
        if channel not in ("review", "announcement"):
            raise ValueError("Unexpected historical source")
        window = Window(app=app, channel=channel, after=HISTORY_START, through=base.plan.cutoff)
        _check_row(row, games[app], window, base)
        if source.gid:
            gids.add(int(source.gid))
        if row.transition:
            changes[note.key] = row.transition
        if item.screening:
            screening[note.key] = item.screening
        fragments.add(note.span.sha256)
        documents.add(source.sha256)
        sources[source.key] = source
        notes[note.key] = note
        apps[note.key] = app
        anchors.setdefault(app, []).append(note.key)
        grades[note.key] = item.grade
    if (
        len(apps) != doc.searchable
        or not set(doc.new_games) <= anchors.keys()
        or dict(Counter(grades.values())) != doc.grades
    ):
        raise ValueError("Snapshot count mismatch")
    plan = Plan.model_validate(dict(base.plan.model_dump(), games=list(games.values())))
    pack = replace(
        base,
        revision=doc.revision,
        games=games,
        plan=plan,
        notes=notes,
        sources=sources,
        screening=screening,
        changes=changes,
        apps=apps,
        anchors=anchors,
    )
    return Snapshot(pack, doc, grades)


def load(folder: Path = BUNDLE, *, base: Pack | None = None) -> Snapshot:
    """Load local packaged data. The CLI never accepts an arbitrary snapshot path."""
    doc = manifest(folder)
    raw = _payload(folder, doc)
    return _project(expanded_pack() if base is None else base, doc, raw)
