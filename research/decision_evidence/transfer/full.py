"""A local, mixed-role search over the v0.5 statement snapshot. No synthetic text in evidence."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import numpy as np

from funatlas.studio import case_index, statement_index
from research.design_knowledge.audit import library

from ..assignment import INDEX
from ..common import check, digest, fingerprint, read, save, seal
from ..frame import FRAME, earlier
from .corpus import DRAW, HERE, LIB, ROOT, admissible
from .retrieve import PLAYERS
from .search import View, fuse, vectors

ALL = ROOT / "full.json"
AVOID = ROOT / "previous-apps.json"
WIKI = ROOT / "wiki.f32"
ROLES = {"review": "player", "discussion": "player", "announcement": "developer", "wiki": "rule"}


def catalog(pack):
    return {
        k: dict(
            app=pack.apps[k],
            genre=pack.genres.get(pack.apps[k]),
            role=ROLES[pack.sources[note.source].channel],
            text=note.statement,
            allowed=bool(admissible(note.statement)),
            document=note.digest,
        )
        for k, note in sorted(pack.notes.items())
    }


def prepare():
    seal(
        "f01-followup",
        method=fingerprint(HERE / "followup.md"),
        indexing=fingerprint(HERE / "full.py"),
    )
    pack = library()
    corpus = catalog(pack)
    seen = earlier(pack) | {t["app"] for t in read(FRAME).values()}
    previous = seen | {pack.apps[k] for group in read(DRAW).values() for k in group}
    check(all(corpus[k]["text"] == r["text"] for k, r in read(LIB).items()), "Edition drift")
    save(ALL, corpus)
    save(AVOID, sorted(previous))
    print(seal("f02-snapshot", catalog=digest(corpus), earlier=digest(sorted(previous))))
    print(Counter((r["role"], r["allowed"]) for r in corpus.values()))
    print(
        "Remaining",
        Counter(
            (r["role"], r["genre"])
            for r in corpus.values()
            if r["allowed"] and r["app"] not in previous
        ),
    )


def load_view(pack, encoder, docs, *, wiki=WIKI, announcements=INDEX, accounts=PLAYERS):
    check(catalog(pack) == docs, "Edition metadata mismatch")
    updates = case_index.load(announcements, pack)
    players = statement_index.load(accounts, pack)
    items = {k: dict(state="index", text=r["text"]) for k, r in docs.items() if r["role"] == "rule"}
    keys, features = vectors(encoder, items, Path(wiki))
    idx = dict(zip(updates.keys, updates.rows, strict=True))
    idx.update(zip((k for k, _ in statement_index.documents(pack)), players, strict=True))
    idx.update(zip(keys, features, strict=True))
    order = sorted(idx)
    return View(order, np.stack([idx[k] for k in order]), {k: v["text"] for k, v in docs.items()})


def lookup(engine, encoder, text, probes, *, excluded=frozenset(), limit=16):
    """Apply all title withdrawals before fusion. Preserve the raw question once."""
    check(1 <= limit <= 100 and len(probes) <= 2, "Bad search bounds")
    lists = []
    for phrase in dict.fromkeys([text, *probes]):
        check(type(phrase) is str and 1 <= len(phrase.strip()) <= 1200, "Invalid query")
        vec = np.asarray(encoder.query(phrase), dtype=np.float64)
        rank = engine.rank(phrase, vec)
        lists.extend(
            [[k for k in lane if k not in excluded] for lane in (rank.dense, rank.lexical)]
        )
    return {"literal": fuse(*lists[:2])[:limit], "planned": fuse(*lists)[:limit]}


if __name__ == "__main__":
    prepare()
