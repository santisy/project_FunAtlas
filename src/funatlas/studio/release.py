"""Select the current public release without changing a registered research edition."""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path

from ..config import Settings
from ..db import database
from ..embedding import Encoder
from ..encoder_assets import MODEL_REV
from . import discovery, service, snapshot, updates
from .pack import Pack
from .sources import Key


@dataclass(frozen=True, kw_only=True)
class SnapshotLibrary(service.Library):
    grades: dict[str, snapshot.Grade]


class Inspection(discovery.Inspection):
    snapshot_checks: dict[Key, snapshot.Grade]


def inspect(lib: SnapshotLibrary, edition: str, keys: list[str]) -> Inspection:
    result = discovery.inspect(lib, edition, keys)
    checks = {k: lib.grades[k] for k in keys if k in lib.grades}
    guidance = result.guidance
    if checks:
        guidance += (
            " Snapshot checks cover only the listed keys. Paired means two isolated AI readers"
            " endorsed this specific record. Cohort means the batch passed a sample audit and"
            " this record was outside the sample. Earlier identifies the two v0.4 review updates."
            " These labels do not indicate human verification."
        )
    return Inspection(
        edition=edition, records=result.records, guidance=guidance, snapshot_checks=checks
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


def active() -> snapshot.Snapshot:
    bundle = snapshot.load()
    path = os.environ.get("FUNATLAS_UPDATE")
    if not path:
        return bundle
    return replace(bundle, pack=updates.load(bundle.pack, Path(path)).pack)


def snapshot_pack() -> Pack:
    return active().pack


@contextmanager
def open_snapshot(settings: Settings) -> Iterator[SnapshotLibrary]:
    selected = active()
    pack = selected.pack
    with database(isolated(settings), max_size=3, read_only=True) as pool:
        with pool.connection() as conn:
            edition, model = service.pin(conn, pack)
        encoder = Encoder(settings.cache) if model == MODEL_REV else None
        yield SnapshotLibrary(pack, edition, encoder, pool, grades=selected.grades)
