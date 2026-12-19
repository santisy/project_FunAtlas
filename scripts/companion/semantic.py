"""Optional multilingual E5 recall. Passage features carry a model and document signature."""

from __future__ import annotations

import argparse
import os
import tempfile
from collections.abc import Callable
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from funatlas.config import Settings
from funatlas.embedding import Encoder
from research.decision_evidence.transfer import search as historical

from .knowledge import Knowledge, load

vectors: Callable[
    [Encoder, dict[str, dict[str, str]], Path], tuple[list[str], NDArray[np.float32]]
] = historical.vectors


def _texts(k: Knowledge) -> dict[str, dict[str, str]]:
    return {i: {"state": "index", "text": k.pack.notes[i].statement} for i in k.index}


def build(k: Knowledge, encoder: Encoder, path: Path) -> int:
    """Publish once after validating the complete, non-executable float matrix."""
    if path.exists() or path.is_symlink():
        raise FileExistsError("Choose a fresh vector file.")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as temp:
        target = Path(temp) / "vectors.f32"
        keys, _ = vectors(encoder, _texts(k), target)
        os.link(target, path)
        return len(keys)


class Semantic:
    def __init__(self, k: Knowledge, encoder: Encoder, path: Path):
        if not path.is_file() or path.is_symlink():
            raise ValueError("Build the vector file before selecting semantic search.")
        self.encoder = encoder
        self.keys, self.matrix = vectors(encoder, _texts(k), path)
        self.pos = {key: i for i, key in enumerate(self.keys)}

    def rank(self, text: str, eligible: set[str]) -> list[str]:
        if not eligible:
            return []
        query = np.asarray(self.encoder.query(text), dtype=np.float64)
        if query.shape != (self.matrix.shape[1],) or not np.all(np.isfinite(query)):
            raise ValueError("Invalid query embedding.")
        positions = np.array(sorted(self.pos[k] for k in eligible))
        # Filter before selection and keep a deterministic order for equal distances.
        score = np.einsum("ij,j->i", self.matrix, query)[positions]
        ranked = positions[np.argsort(-score, kind="stable")[:80]]
        return [self.keys[i] for i in ranked]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--update", type=Path)
    args = p.parse_args()
    count = build(load(args.update), Encoder(Settings().cache), args.out)
    print("Indexed", count, "statements in", args.out)


if __name__ == "__main__":
    main()
