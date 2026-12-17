"""Release-bound per-token features for local scoring. No model is trained by this module."""

from __future__ import annotations

import argparse
import os
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import cast

import numpy as np
from numpy.typing import NDArray

from ..config import Settings
from ..embedding import Encoder
from . import snapshot, statement_index
from .pack import Pack
from .statement_index import WIDTH, Matrix

Ids = NDArray[np.uint32]
MAGIC = b"FunAtlasTokenFeatures/1\n"
UNIT = WIDTH * 4 + 4


@dataclass(frozen=True)
class Vectors:
    pieces: Ids
    rows: Matrix
    pooled: Matrix


@dataclass(frozen=True)
class Index:
    edition: str
    offsets: Ids
    pieces: Ids
    rows: Matrix


def features(encoder: Encoder, text: str, *, query: bool) -> Vectors:
    """Use the existing pooled retrieval checkpoint and retain normalized word-piece rows."""
    prefix = "query: " if query else "passage: "
    full = prefix + text
    item = encoder.tokenizer.encode(full)
    if item.overflowing:
        raise ValueError("Text exceeds the encoder limit. Search a shorter phrase.")
    mask = np.asarray([item.attention_mask], dtype=np.int64)
    raw = encoder.session.run(
        ["last_hidden_state"],
        {
            "input_ids": np.asarray([item.ids], dtype=np.int64),
            "token_type_ids": np.zeros_like(mask),
            "attention_mask": mask,
        },
    )
    states = cast(Matrix, raw[0])[0]
    mean = np.mean(states[mask[0] == 1], axis=0, dtype=np.float64)
    length = np.linalg.norm(mean)
    if states.shape != (len(item.ids), WIDTH) or not np.isfinite(length) or length <= 0:
        raise ValueError("Invalid encoder response")
    ids = [
        i
        for i, (start, end) in enumerate(item.offsets)
        if end > len(prefix) and any(c.isalnum() for c in full[max(start, len(prefix)) : end])
    ]
    if not ids:
        raise ValueError("No word tokens in the search text")
    rows = states[ids]
    norms = np.linalg.norm(rows, axis=1, keepdims=True)
    if not np.all(np.isfinite(norms) & (norms > 0)):
        raise ValueError("Invalid token features")
    return Vectors(
        np.asarray(item.ids, dtype="<u4")[ids],
        np.asarray(rows / norms, dtype="<f4"),
        np.asarray(mean / length, dtype="<f4"),
    )


def _header(pack: Pack) -> bytes:
    return MAGIC + sha256(statement_index.signature(pack)).digest()


def build(path: Path, pack: Pack, encoder: Encoder, pooled: Matrix) -> str:
    """Atomically publish a new matrix, verifying every document against the pooled index."""
    if path.exists() or path.is_symlink():
        raise FileExistsError("Choose a new path for the token index")
    count = sum(1 for _ in statement_index.documents(pack))
    if not count or pooled.shape != (count, WIDTH):
        raise ValueError("Expected a statement index for this edition")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    head = _header(pack)
    total = sha256(head)
    offsets = [0]
    ids: list[Ids] = []
    with NamedTemporaryFile(dir=path.parent) as out:
        out.write(head)
        for i, (_, text) in enumerate(statement_index.documents(pack)):
            data = features(encoder, text, query=False)
            if not np.allclose(data.pooled, pooled[i], atol=1e-5, rtol=0):
                raise ValueError("Token features differ from the statement index")
            offsets.append(offsets[-1] + len(data.pieces))
            if offsets[-1] >= 2**32:
                raise ValueError("Too many tokens for a single index. Split the corpus.")
            ids.append(data.pieces)
            chunk = data.rows.tobytes()
            out.write(chunk)
            total.update(chunk)
        for table in (np.concatenate(ids), np.asarray(offsets, dtype="<u4")):
            chunk = table.tobytes()
            out.write(chunk)
            total.update(chunk)
        out.write(total.digest())
        out.flush()
        os.fsync(out.fileno())
        os.link(out.name, path)
    return total.hexdigest()


def load(path: Path, pack: Pack, vocabulary: int) -> Index:
    """Read a fixed binary layout without deserialization or external side effects."""
    head = _header(pack)
    n = sum(1 for _ in statement_index.documents(pack))
    if not n or not path.is_file() or path.is_symlink():
        raise ValueError("Expected a local token index")
    count, extra = divmod(path.stat().st_size - len(head) - 4 * (n + 1) - 32, UNIT)
    if extra or not n <= count <= min(256 * n, 2**32 - 1):
        raise ValueError("Unexpected length of the token index")
    # Read once so a later change on disk cannot alter a running service.
    raw = path.read_bytes()
    if not raw.startswith(head) or sha256(memoryview(raw)[:-32]).digest() != raw[-32:]:
        raise ValueError("Wrong edition or damaged token features")
    rows = np.frombuffer(raw, "<f4", count * WIDTH, len(head)).reshape(count, WIDTH)
    ids = np.frombuffer(raw, "<u4", count, len(head) + count * WIDTH * 4)
    cuts = np.frombuffer(raw, "<u4", n + 1, len(head) + count * UNIT)
    if (
        cuts[0] != 0
        or cuts[-1] != count
        or np.any(cuts[1:] <= cuts[:-1])
        or np.any(np.diff(cuts) > 256)
        or np.any(ids >= vocabulary)
    ):
        raise ValueError("Damaged token bounds or vocabulary")
    for start in range(0, len(rows), 8192):
        if not np.allclose(np.linalg.norm(rows[start : start + 8192], axis=1), 1, atol=1e-4):
            raise ValueError("Invalid token lengths")
    return Index(pack.revision, cuts, ids, rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--index", required=True, type=Path, help="Verified pooled statement index")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    pack = snapshot.load().pack
    pooled = statement_index.load(args.index, pack)
    encoder = Encoder(Settings().cache)
    if not args.check:
        print("Digest", build(args.path, pack, encoder, pooled), flush=True)
    data = load(args.path, pack, encoder.tokenizer.get_vocab_size())
    print("Verified", len(data.offsets) - 1, "statements,", len(data.rows), "tokens,", data.edition)


if __name__ == "__main__":
    main()
