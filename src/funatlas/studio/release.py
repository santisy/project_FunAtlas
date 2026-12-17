"""Select the current public release without changing a registered research edition."""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from functools import cached_property
from pathlib import Path

from ..config import Settings
from ..db import database
from ..embedding import Encoder
from ..encoder_assets import MODEL_REV
from . import discovery, interactions, service, snapshot, updates
from .pack import Pack
from .snapshot_titles import SnapshotNames
from .sources import Key
from .statement_search import Statements


@dataclass(frozen=True, kw_only=True)
class SnapshotLibrary(service.Library):
    grades: dict[str, snapshot.Grade]
    highlights: dict[str, interactions.Hint] = field(default_factory=dict)

    @cached_property
    def statements(self) -> Statements:
        return Statements(self.pack)


class Inspection(discovery.Inspection):
    snapshot_checks: dict[Key, snapshot.Grade]
    highlights: dict[Key, interactions.Hint]


def inspect(lib: SnapshotLibrary, edition: str, keys: list[str]) -> Inspection:
    result = discovery.inspect(lib, edition, keys)
    checks = {k: lib.grades[k] for k in keys if k in lib.grades}
    highlights = {k: lib.highlights[k] for k in keys if k in lib.highlights}
    for key, hint in highlights.items():
        note = lib.pack.notes.get(key)
        if note is None or (key, note.statement, note.limit) != (
            hint.key,
            hint.statement,
            hint.limit,
        ):
            raise ValueError("Interaction no longer matches its source note")
    guidance = result.guidance
    if checks:
        guidance += (
            " Snapshot checks cover only the listed keys. Paired means two isolated AI readers"
            " endorsed this specific record. Cohort means the batch passed a sample audit and"
            " this record was outside the sample. Earlier identifies the two v0.4 review updates."
            " These labels do not indicate human verification."
        )
    if highlights:
        guidance += (
            " Each highlight points to two phrases in one review note. System describes a"
            " reported game effect, behavior a reported action and feeling an expressed reaction."
            " Use the complete statement and its limit. Each key still counts as one source."
        )
    return Inspection(
        edition=edition,
        records=result.records,
        guidance=guidance,
        snapshot_checks=checks,
        highlights=highlights,
    )


def configured_version() -> str:
    version = os.environ.get("FUNATLAS_EDITION", "v04")
    if version not in {"v03", "v04", "v05"}:
        raise ValueError("FUNATLAS_EDITION must be v03 or v04 or v05")
    return version


def isolated(settings: Settings) -> Settings:
    """The shared table format has one head per field plan. Keep v0.4 independently usable."""
    if len(settings.schema) > 59:
        raise ValueError("For v0.5, keep FUNATLAS_SCHEMA at most 59 characters before the suffix")
    return replace(settings, schema=settings.schema + "_v05")


def active(bundle: snapshot.Snapshot | None = None) -> snapshot.Snapshot:
    bundle = bundle or snapshot.load()
    path = os.environ.get("FUNATLAS_UPDATE")
    if not path:
        return bundle
    return replace(bundle, pack=updates.load(bundle.pack, Path(path)).pack)


def snapshot_pack() -> Pack:
    return active().pack


@contextmanager
def open_snapshot(settings: Settings) -> Iterator[SnapshotLibrary]:
    # Bind highlights to the pinned base. A later operator update only appends observations.
    base = snapshot.load()
    highlights = interactions.load(base.pack)
    selected = active(base)
    # Pin the resolver at serving time. Packaged observations keep their original projection.
    pack = replace(selected.pack, title_resolver=SnapshotNames)
    with database(isolated(settings), max_size=3, read_only=True) as pool:
        with pool.connection() as conn:
            edition, model = service.pin(conn, pack)
        encoder = Encoder(settings.cache) if model == MODEL_REV else None
        yield SnapshotLibrary(
            pack, edition, encoder, pool, grades=selected.grades, highlights=highlights
        )
