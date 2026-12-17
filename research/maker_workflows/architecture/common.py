"""Write-once records. Never import test data from retrieval code."""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

BASE = Path(".cache/work/architecture")
HERE = Path("research/maker_workflows/architecture")
INDEX = Path(".cache/work/synthesis/notes.f32")
EDITION = "a3d97f68c7970d729766839579c4c0deb300b8c4f3b6e023386e3882105972ea"
REVISION = "c7bce2f3e8ba63bc248030ba3be2e6eb83c536d7f21bf43941cec70f3ced5254"
GENRES = ("deckbuilder", "puzzle", "management", "idle", "arcade", "tabletop")


def check(ok, message):
    if not ok:
        raise ValueError(message)


def raw(data):
    return json.dumps(
        data, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def digest(data):
    return sha(raw(data))


def fingerprint(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def save_bytes(path, data):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    check(not path.is_symlink(), "Unexpected link")
    if path.exists():
        check(path.read_bytes() == data, f"Changed frozen record {path.name}")
        return
    with path.open("xb") as f:
        f.write(data)


def save(path, value):
    save_bytes(path, raw(value) + b"\n")


def table(path, columns, *, sep="\t"):
    check(
        path.is_file() and not path.is_symlink() and path.stat().st_size < 1024**2, "Invalid table"
    )
    with path.open(encoding="utf8", newline="") as f:
        reader = csv.DictReader(f, delimiter=sep, quoting=csv.QUOTE_NONE)
        check(reader.fieldnames == columns.split(), f"{path.name} header")
        rows = list(reader)
    check(
        all(
            None not in r and all(s and s == s.strip() and s.isprintable() for s in r.values())
            for r in rows
        ),
        f"{path.name} columns",
    )
    return rows
