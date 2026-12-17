"""Local features for developer announcements. Build once, then open without deserialization."""

import argparse
import os
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np

from ..config import Settings
from ..embedding import Encoder
from ..encoder_assets import MODEL_REV
from . import snapshot
from .pack import Pack
from .statement_index import WIDTH, Matrix

_MAGIC = b"FunAtlasAnnouncements/1\n"


@dataclass(frozen=True)
class Announcements:
    revision: str
    keys: tuple[str, ...]
    rows: Matrix


def signature(pack: Pack, keys: tuple[str, ...]) -> bytes:
    h = sha256(f"{pack.revision} {MODEL_REV} {WIDTH}\n".encode())
    for key in keys:
        note = pack.notes[key]
        if pack.sources[note.source].channel != "announcement":
            raise ValueError("Wrong source for a change record")
        h.update(f"{key}\0{pack.apps[key]}\0{note.statement}\n".encode())
    return _MAGIC + h.digest()


def build(path: Path, pack: Pack, encoder: Encoder) -> str:
    if path.exists() or path.is_symlink():
        raise FileExistsError("Use a new announcement index path")
    keys = tuple(sorted(pack.changes))
    if not keys:
        raise ValueError("This edition has no announcements")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent) as f:
        head = signature(pack, keys)
        f.write(head)
        h = sha256(head)
        for key in keys:
            vector = encoder.passages([pack.notes[key].statement])[0]
            row = np.asarray(vector, dtype="<f4")
            if row.shape != (WIDTH,) or not np.isclose(np.linalg.norm(row), 1, atol=1e-4):
                raise ValueError("Expected a normalized announcement vector")
            data = row.tobytes()
            h.update(data)
            f.write(data)
        f.write(h.digest())
        f.flush()
        os.fsync(f.fileno())
        os.link(f.name, path)
    return h.hexdigest()


def load(path: Path, pack: Pack) -> Announcements:
    keys = tuple(sorted(pack.changes))
    head = signature(pack, keys)
    n = len(keys)
    size = len(head) + n * WIDTH * 4 + 32
    if not n or path.is_symlink() or not path.is_file() or path.stat().st_size != size:
        raise ValueError("Expected a local announcement index for this snapshot")
    content = path.read_bytes()
    if (
        len(content) != size
        or not content.startswith(head)
        or sha256(memoryview(content)[:-32]).digest() != content[-32:]
    ):
        raise ValueError("Damaged or mismatched announcement index")
    rows = np.frombuffer(content, dtype="<f4", count=n * WIDTH, offset=len(head)).reshape(n, WIDTH)
    if not np.allclose(np.linalg.norm(rows, axis=1), 1, atol=1e-4):
        raise ValueError("Corrupt announcement vectors")
    return Announcements(pack.revision, keys, rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    pack = snapshot.load().pack
    if not args.check:
        print("Digest", build(args.output, pack, Encoder(Settings().cache)), flush=True)
    entries = load(args.output, pack)
    print("Verified", len(entries.keys), "announcements", entries.revision)


if __name__ == "__main__":
    main()
