"""A controlled late-interaction probe with the existing E5 checkpoint and no new training.

This is a representation test. E5 was trained for pooled retrieval. It is not a ColBERT
checkpoint. Retain each non-punctuation token once and keep original offsets. No query,
answer, target ID, handbook summary or game label is used to compute token embeddings.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from funatlas.config import Settings
from funatlas.embedding import Encoder
from funatlas.encoder_assets import MODEL_REV
from funatlas.studio import snapshot, statement_index
from research.maker_workflows.architecture.common import (
    BASE,
    INDEX,
    REVISION,
    check,
    digest,
    fingerprint,
    read,
    save,
)

LAB = Path(".cache/work/interaction")
DOCS = BASE / "edition/public.json"
TOKENS = LAB / "tokens"
WIDTH = statement_index.WIDTH
FILES = ("rows.f32", "pieces.u32", "offsets.u32")


@dataclass(frozen=True)
class Passage:
    ids: np.ndarray
    tokens: np.ndarray
    pooled: np.ndarray


def encode(model: Encoder, text: str, *, question=False) -> Passage:
    lead = "query: " if question else "passage: "
    raw = lead + text
    item = model.tokenizer.encode(raw)
    mask = np.asarray([item.attention_mask], dtype=np.int64)
    inputs = {
        "input_ids": np.asarray([item.ids], dtype=np.int64),
        "attention_mask": mask,
        "token_type_ids": np.zeros_like(mask),
    }
    states = model.session.run(["last_hidden_state"], inputs)[0][0]
    pooled = np.mean(states[mask[0] == 1], axis=0, dtype=np.float64)
    pooled /= np.linalg.norm(pooled)
    offsets = [
        j
        for j, (a, b) in enumerate(item.offsets)
        if b > len(lead) and any(c.isalnum() for c in raw[max(len(lead), a) : b])
    ]
    check(offsets, "No lexical tokens")
    rows = states[offsets]
    norm = np.linalg.norm(rows, axis=1, keepdims=True)
    check(np.all(np.isfinite(norm) & (norm > 0)), "Invalid token")
    return Passage(
        ids=np.asarray(item.ids, dtype="<u4")[offsets],
        tokens=np.asarray(rows / norm, dtype="<f4"),
        pooled=np.asarray(pooled, dtype="<f4"),
    )


def documents():
    pack = snapshot.load().pack
    check(pack.revision == REVISION, "Changed release")
    players = read(DOCS)
    expected = dict(statement_index.documents(pack))
    check(expected == {k: n["statement"] for k, n in players.items()}, "Content changed")
    return pack, expected


def build(model: Encoder) -> None:
    pack, notes = documents()
    reference = statement_index.load(INDEX, pack)
    check(not (TOKENS / "manifest.json").exists(), "Index already present")
    TOKENS.mkdir(parents=True, exist_ok=True, mode=0o700)
    folder = TOKENS / str(os.getpid())
    folder.mkdir(mode=0o700)
    ticks = [0]
    worst = 0.0
    with (folder / FILES[0]).open("xb") as vectors, (folder / FILES[1]).open("xb") as ids:
        for i, text in enumerate(notes.values()):
            line = encode(model, text)
            dist = float(np.max(np.abs(reference[i] - line.pooled)))
            worst = max(dist, worst)
            check(dist < 1e-4, f"Changed pooled output at {i} by {dist}")
            line.tokens.tofile(vectors)
            line.ids.tofile(ids)
            ticks.append(ticks[-1] + len(line.ids))
            if i % 500 == 0:
                print("Passages", i, "tokens", ticks[-1], "error", worst, flush=True)
        os.fsync(vectors.fileno())
        os.fsync(ids.fileno())
    with (folder / FILES[2]).open("xb") as f:
        np.asarray(ticks, dtype="<u4").tofile(f)
        os.fsync(f.fileno())
    for name in FILES:
        os.link(folder / name, TOKENS / name)
        (folder / name).unlink()
    folder.rmdir()
    save(
        TOKENS / "manifest.json",
        dict(
            revision=REVISION,
            model=MODEL_REV,
            records=digest(notes),
            index=fingerprint(INDEX),
            source=fingerprint(Path(__file__)),
            shape=[len(notes), ticks[-1], WIDTH],
            error=worst,
            sha256={name: fingerprint(TOKENS / name) for name in FILES},
        ),
    )
    print("Verified", len(notes), "tokens", ticks[-1], "max delta", worst, flush=True)


def open_index():
    meta = read(TOKENS / "manifest.json")
    pack, notes = documents()
    check(
        meta["model"] == MODEL_REV
        and meta["revision"] == REVISION
        and meta["records"] == digest(notes)
        and meta["source"] == fingerprint(Path(__file__))
        and meta["index"] == fingerprint(INDEX)
        and meta["sha256"] == {name: fingerprint(TOKENS / name) for name in FILES},
        "Changed experiment materials",
    )
    rows = np.memmap(TOKENS / FILES[0], dtype="<f4", mode="r").reshape(-1, WIDTH)
    pieces = np.memmap(TOKENS / FILES[1], dtype="<u4", mode="r")
    cuts = np.memmap(TOKENS / FILES[2], dtype="<u4", mode="r")
    check(
        meta["shape"] == [len(notes), len(rows), WIDTH]
        and len(rows) == len(pieces)
        and cuts[0] == 0
        and cuts[-1] == len(rows)
        and len(cuts) == len(notes) + 1
        and np.all(cuts[:-1] < cuts[1:]),
        "Bad token alignment",
    )
    return notes, statement_index.load(INDEX, pack), rows, pieces, cuts


if __name__ == "__main__":
    build(Encoder(Settings().cache))
