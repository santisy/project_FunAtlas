"""Export the installed v0.5 catalog and attributed evidence offline."""

import argparse
import io
import json
import os
import stat
from collections import Counter, defaultdict
from collections.abc import Iterator
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path

from pydantic import Field

from funatlas.studio import discovery, interactions, snapshot
from funatlas.studio.pack import Pack

from .isolation import ROOT
from .package import GameRow, manifest, read

PRIVATE = ROOT / ".private"
DEFAULT = "v05-tables"


class TableError(ValueError):
    """Safe to display without quoting source data."""


class EvidenceRow(discovery.Evidence):
    snapshot_check: snapshot.Grade | None = Field(default=None, exclude_if=lambda v: v is None)
    highlight: interactions.Hint | None = Field(default=None, exclude_if=lambda v: v is None)


def catalog(pack: Pack) -> bytes:
    """Reconcile both lists of keys with the searchable index, including empty games."""
    remaining = pack.apps.copy()
    rows = io.BytesIO()
    for app, game in sorted(pack.catalog.items()):
        leads = sorted(pack.candidates.get(app, []))
        notes = sorted(pack.anchors.get(app, []))
        for keys, records in ((leads, pack.proposals), (notes, pack.notes)):
            for key in keys:
                if key not in records or remaining.pop(key, None) != app:
                    raise TableError("Duplicate or misplaced catalog reference")
        row = GameRow(
            app=app,
            genre=pack.genres[app],
            game=game.title,
            store=game.link,
            tags=[pack.facets[tag] for tag in game.tags if tag in pack.facets],
            lead_keys=leads,
            note_keys=notes,
            reviews=game.reviews,
            retrieved=pack.fetched[app].isoformat(),
        )
        rows.write(snapshot.encode(row))
    if remaining or len(pack.apps) != len(pack.notes) + len(pack.proposals):
        raise TableError("Incomplete catalog index")
    return rows.getvalue()


def pretty(value: object) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()


def build() -> dict[str, bytes]:
    """Use the pinned loaders directly, independent of local updates and search settings."""
    return project(snapshot.load())


def project(data: snapshot.Snapshot) -> dict[str, bytes]:
    """Build the same table rows for both the standalone files and the offline explorer."""
    pack = data.pack
    hints = interactions.load(pack)
    keys = sorted(pack.apps)
    records = discovery.describe(pack, pack.revision, keys).records
    if (
        len(keys) != data.manifest.searchable
        or [item.key for item in records] != keys
        or not hints.keys() <= data.grades.keys() <= pack.notes.keys()
        or Counter(data.grades.values()) != data.manifest.grades
    ):
        raise TableError("Incomplete or inconsistent snapshot index")

    evidence = io.BytesIO()
    counts: Counter[str] = Counter()
    digests = defaultdict(sha256)
    for item in records:
        hint = hints.get(item.key)
        if hint and (
            item.source != "review"
            or (item.key, item.statement, item.limit) != (hint.key, hint.statement, hint.limit)
            or hint.cue not in item.statement
            or hint.result not in item.statement
        ):
            raise TableError("Highlight disagrees with its source note")
        row = EvidenceRow(
            **item.model_dump(), snapshot_check=data.grades.get(item.key), highlight=hint
        )
        line = snapshot.encode(row)
        evidence.write(line)
        counts[item.source] += 1
        digests[item.source].update(line)

    version = {
        "format": "funatlas-snapshot-tables-1",
        "dataset": pack.revision,
        "cutoff": pack.plan.cutoff.isoformat(),
        "snapshot_manifest_sha256": snapshot.MANIFEST_SHA256,
        "interactions_sha256": interactions.BUNDLE_SHA256,
        "counts": {"catalog": len(pack.catalog), "searchable": len(keys)},
        "sources": {
            source: {"records": count, "sha256": digests[source].hexdigest()}
            for source, count in counts.items()
        },
        "snapshot_checks": data.manifest.grades,
        "highlights": Counter(h.type for h in hints.values()),
        "topics": {key: topic.en for key, topic in pack.topics.items()},
    }
    files = {
        "games.jsonl": catalog(pack),
        "games.schema.json": pretty(GameRow.model_json_schema()),
        "evidence.jsonl": evidence.getvalue(),
        "evidence.schema.json": pretty(EvidenceRow.model_json_schema()),
        "version.json": pretty(version),
        "wiki-notice.md": read(ROOT / "docs/v04/wiki-notice.md"),
    }
    files["CHECKSUMS.sha256"] = manifest(files)
    return files


@contextmanager
def directory(path: str | Path, parent: int | None = None) -> Iterator[int]:
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
    try:
        yield fd
    finally:
        os.close(fd)


def verify(folder: int, files: dict[str, bytes]) -> None:
    if set(os.listdir(folder)) != files.keys():
        raise TableError("Missing or unexpected table files")
    for filename, content in files.items():
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        with os.fdopen(os.open(filename, flags, dir_fd=folder), "rb") as stream:
            info = os.fstat(stream.fileno())
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_nlink != 1
                or stream.read(len(content) + 1) != content
            ):
                raise TableError(f"Snapshot mismatch in {filename}")


def export(name: str = DEFAULT, *, check: bool = False) -> None:
    """Only create new files below the private root. Rebuild for a read-only comparison."""
    if not name or name == ".." or Path(name).name != name:
        raise TableError("Choose a single directory name under .private/")
    if not check and (PRIVATE / name).exists():
        raise FileExistsError
    files = build()
    if not check:
        PRIVATE.mkdir(mode=0o700, exist_ok=True)
    with directory(PRIVATE) as root:
        if not check:
            os.mkdir(name, mode=0o700, dir_fd=root)
        with directory(name, root) as folder:
            if not check:
                for filename, content in files.items():
                    fd = os.open(
                        filename, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600, dir_fd=folder
                    )
                    with os.fdopen(fd, "wb") as stream:
                        stream.write(content)
            verify(folder, files)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", default=DEFAULT, help="Directory name under .private/")
    parser.add_argument("--check", action="store_true", help="Verify against the installed edition")
    args = parser.parse_args()
    try:
        export(args.name, check=args.check)
    except FileExistsError:
        parser.error("Output exists. Use --check or choose a fresh --name.")
    except TableError as exc:
        parser.error(str(exc))
    except (OSError, ValueError):
        parser.error("Could not verify the installed snapshot or its table files.")
    print("Verified" if args.check else "Wrote and verified", PRIVATE / args.name)


if __name__ == "__main__":
    main()
