"""Offline retrieval against reviewed notes. Index descriptions are never evidence."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from funatlas.embedding import Encoder
from funatlas.encoder_assets import MODEL_REV
from funatlas.studio import case_index, statement_index
from funatlas.studio.statement_search import expression

from ..common import check, digest
from .corpus import ROOT

MATRIX = ROOT / "interactions.f32"
WIDTH = statement_index.WIDTH


def vectors(
    encoder: Encoder, translations: dict[str, dict[str, str]], path: Path = MATRIX
) -> tuple[list[str], NDArray[np.float32]]:
    keys = sorted(k for k, v in translations.items() if v["state"] == "index")
    check(bool(keys), "Empty index")
    header = digest([MODEL_REV, WIDTH, [[k, translations[k]["text"]] for k in keys]]).encode()
    if not path.exists():
        batches = []
        for start in range(0, len(keys), 16):
            sentences = [translations[k]["text"] for k in keys[start : start + 16]]
            batches.extend(encoder.passages(sentences))
        matrix = np.asarray(batches, dtype="<f4")
        check(matrix.shape == (len(keys), WIDTH), "Incorrect feature shape")
        check(np.allclose(np.linalg.norm(matrix, axis=1), 1, atol=1e-4), "Corrupt vector")
        data = header + matrix.tobytes()
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with path.open("xb") as f:
            f.write(data + sha256(data).digest())
    check(
        not path.is_symlink()
        and path.is_file()
        and path.stat().st_size == 96 + len(keys) * WIDTH * 4,
        "Unexpected feature file",
    )
    blob = path.read_bytes()
    check(blob[:64] == header and sha256(blob[:-32]).digest() == blob[-32:], "Wrong features")
    matrix = np.frombuffer(blob, dtype="<f4", offset=64, count=len(keys) * WIDTH).reshape(
        len(keys), WIDTH
    )
    check(np.allclose(np.linalg.norm(matrix, axis=1), 1, atol=1e-4), "Corrupt index")
    return keys, matrix


def fuse(*lists: Iterable[str]) -> list[str]:
    scores = {}
    for lane in lists:
        for rank, k in enumerate(lane, 1):
            scores[k] = scores.get(k, 0.0) + 1.0 / (60 + rank)
    return sorted(scores, key=lambda k: (-scores[k], k))


@dataclass(frozen=True)
class Lanes:
    lexical: list[str]
    dense: list[str]

    @property
    def hybrid(self):
        return fuse(self.lexical, self.dense)


class View:
    """The key order is part of the vector format and the tie policy."""

    def __init__(self, keys, matrix, texts):
        self.keys = tuple(keys)
        check(
            tuple(sorted(texts)) == self.keys and len(self.keys) == len(matrix),
            "View order mismatch",
        )
        self.matrix = matrix
        self.db = sqlite3.connect(":memory:")
        self.db.execute("CREATE VIRTUAL TABLE docs USING fts5(t,tokenize='porter unicode61')")
        self.db.executemany("INSERT INTO docs VALUES(?)", ((texts[k],) for k in keys))
        self.db.execute("INSERT INTO docs(docs) VALUES('optimize')")
        self.db.execute("PRAGMA query_only=ON")

    def close(self):
        self.db.close()

    def rank(self, text, query):
        rows = []
        if terms := expression([text]):
            rows = self.db.execute(
                "SELECT rowid FROM docs WHERE docs MATCH ? ORDER BY bm25(docs),rowid", (terms,)
            )
        lexical = [self.keys[i - 1] for (i,) in rows]
        scores = self.matrix @ query
        check(scores.shape == (len(self.keys),) and np.isfinite(scores).all(), "Invalid query")
        dense = [self.keys[i] for i in np.argsort(-scores, kind="stable")]
        return Lanes(lexical, dense)


class Search:
    def __init__(self, pack, encoder, releases, sketches, *, features=MATRIX, player_index=None):
        self.encoder = encoder
        index = case_index.load(releases, pack)
        check(set(index.keys) == set(sketches), "Index belongs to another catalog")
        raw = {k: pack.notes[k].statement for k in index.keys}
        keys, derived = vectors(encoder, sketches, features)
        self.raw = View(index.keys, index.rows, raw)
        self.intent = View(keys, derived, {k: sketches[k]["text"] for k in keys})
        self.mixed = None
        if player_index is not None:
            players = statement_index.load(player_index, pack)
            text = dict(statement_index.documents(pack))
            combined = raw | text
            order = sorted(combined)
            rows = dict(zip(index.keys, index.rows, strict=True))
            rows.update(zip(text, players, strict=True))
            self.mixed = View(order, np.stack([rows[k] for k in order]), combined)

    def close(self):
        self.raw.close()
        self.intent.close()
        if self.mixed:
            self.mixed.close()

    def rank(self, text, *, include_mixed=False):
        check(type(text) is str and 1 <= len(text.strip()) <= 1200, "Expected a short query")
        vec = np.asarray(self.encoder.query(text), dtype=np.float64)
        raw = self.raw.rank(text, vec)
        intent = self.intent.rank(text, vec)
        found = dict(
            bm25=raw.lexical,
            dense=raw.dense,
            literal=raw.hybrid,
            interaction=intent.hybrid,
            extended=fuse(raw.lexical, raw.dense, intent.lexical, intent.dense),
        )
        if include_mixed:
            check(self.mixed is not None, "Mixed view disabled")
            found["mixed"] = self.mixed.rank(text, vec).hybrid
        return found
