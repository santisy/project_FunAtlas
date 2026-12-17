"""Build and check a local E5 matrix over the released player statements only."""

import argparse
import os
from collections.abc import Iterator
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np
from numpy.typing import NDArray

from ..config import Settings
from ..embedding import Encoder
from ..encoder_assets import MODEL_REV
from . import snapshot
from .pack import Pack
from .statement_search import PLAYERS

WIDTH = 384
MAGIC = b"FunAtlasStatements/1\n"
Matrix = NDArray[np.float32]


def documents(pack: Pack) -> Iterator[tuple[str, str]]:
    for key, note in sorted(pack.notes.items()):
        if pack.sources[note.source].channel in PLAYERS:
            yield key, note.statement


def signature(pack: Pack) -> bytes:
    identity = sha256(f"{MODEL_REV} {WIDTH} {pack.revision}\n".encode())
    for key, text in documents(pack):
        identity.update(f"{key}\0{text}\n".encode())
    return MAGIC + identity.digest()


def build(path: Path, pack: Pack, encoder: Encoder) -> str:
    """Write once beside the destination. A failed build cannot replace a working file."""
    if path.exists() or path.is_symlink():
        raise FileExistsError("Choose a new file for the statement index")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent) as out:
        head = signature(pack)
        out.write(head)
        digest = sha256(head)
        for _, text in documents(pack):
            vec = np.asarray(encoder.passages([text])[0], dtype="<f4")
            if vec.shape != (WIDTH,) or not np.isclose(np.linalg.norm(vec), 1, atol=1e-4):
                raise ValueError("Invalid passage vector")
            row = vec.tobytes()
            digest.update(row)
            out.write(row)
        out.write(digest.digest())
        out.flush()
        os.fsync(out.fileno())
        os.link(out.name, path)
    return digest.hexdigest()


def load(path: Path, pack: Pack) -> Matrix:
    """Reject a changed snapshot, source, order, model or matrix. No pickle loader."""
    head = signature(pack)
    count = sum(1 for _ in documents(pack))
    size = len(head) + count * WIDTH * 4 + 32
    if path.is_symlink() or not path.is_file() or path.stat().st_size != size:
        raise ValueError("Expected a local statement index for this snapshot")
    raw = path.read_bytes()
    if (
        len(raw) != size
        or not raw.startswith(head)
        or sha256(memoryview(raw)[:-32]).digest() != raw[-32:]
    ):
        raise ValueError("Wrong edition or damaged statement index")
    matrix = np.frombuffer(raw, dtype="<f4", count=count * WIDTH, offset=len(head)).reshape(
        (count, WIDTH)
    )
    if not np.allclose(np.linalg.norm(matrix, axis=1), 1, atol=1e-4):
        raise ValueError("Corrupt passage vector")
    return matrix


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    pack = snapshot.load().pack
    if not args.check:
        print(build(args.output, pack, Encoder(Settings().cache)), flush=True)
    print("Verified", load(args.output, pack).shape, pack.revision)


if __name__ == "__main__":
    main()
