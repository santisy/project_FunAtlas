"""Build a disposable vector edition. An optional local cache stores exact encoder results."""

import json
import sqlite3
from contextlib import closing, contextmanager
from hashlib import sha256
from time import perf_counter

from funatlas.config import Settings
from funatlas.db import database, migrate
from funatlas.embedding import Encoder
from funatlas.encoder_assets import MODEL_REV
from funatlas.studio import interactions, release, snapshot
from funatlas.studio.design_dialogue import offer, research, writer_input
from funatlas.studio.indexing import material, publish
from funatlas.studio.revision_types import ReviewState
from funatlas.studio.service import Library, pin
from research.maker_workflows.effects.edition_replay import disposable
from research.maker_workflows.effects.public_replay import restore

from .bench import EFFECTS, ROOT, lookups, public_makers, read, write

CACHE = ROOT / "vectors.sqlite3"


def prepare(*, existing=False):
    bundle = snapshot.load()
    docs = {d.body_hash: d.text for d in material(bundle.pack)}
    model = Encoder(Settings().cache)
    started = perf_counter()
    ROOT.mkdir(exist_ok=True, parents=True)
    with closing(sqlite3.connect(CACHE)) as saved:
        saved.execute("""CREATE TABLE IF NOT EXISTS vectors(
            encoder TEXT, hash TEXT, vec TEXT, checksum TEXT, PRIMARY KEY(encoder,hash))""")
        if existing:
            # Optional acceleration from the original frozen installation. No write privileges.
            with (
                database(
                    Settings(dsn="postgresql:///funatlas", schema="funatlas"),
                    max_size=1,
                    read_only=True,
                ) as pool,
                pool.connection() as conn,
            ):
                source = conn.execute(
                    """SELECT DISTINCT ON(body_hash) body_hash,embedding::text AS vec
                FROM atlas_unit JOIN atlas_edition USING(edition)
                WHERE encoder=%s AND embedding IS NOT NULL AND body_hash=ANY(%s)
                ORDER BY body_hash,edition""",
                    (MODEL_REV, list(docs)),
                )
                saved.executemany(
                    "INSERT OR IGNORE INTO vectors VALUES(?,?,?,?)",
                    (
                        (MODEL_REV, r["body_hash"], r["vec"], sha256(r["vec"].encode()).hexdigest())
                        for r in source
                    ),
                )
                saved.commit()
        have = {
            k for (k,) in saved.execute("SELECT hash FROM vectors WHERE encoder=?", (MODEL_REV,))
        }
        print("Frozen indexed texts", len(docs), "cached", len(have & docs.keys()), flush=True)
        # No batch padding. Match the installed encoder's single-passage policy.
        for i, key in enumerate(sorted(docs.keys() - have), 1):
            value = json.dumps(model.passages([docs[key]])[0], separators=(",", ":"))
            saved.execute(
                "INSERT INTO vectors VALUES (?,?,?,?)",
                (MODEL_REV, key, value, sha256(value.encode()).hexdigest()),
            )
            if i % 500 == 0:
                print(i, round(perf_counter() - started, 1), flush=True)
                saved.commit()
        saved.commit()


class CachedEncoder(Encoder):
    """Use identical frozen passage vectors. Run the real query encoder for every search."""

    def __init__(self):
        super().__init__(Settings().cache)
        with closing(sqlite3.connect(CACHE.absolute().as_uri() + "?mode=ro", uri=True)) as conn:
            self._passages = {}
            for key, v, checksum in conn.execute(
                "SELECT hash, vec, checksum FROM vectors WHERE encoder=?", (MODEL_REV,)
            ):
                if sha256(v.encode()).hexdigest() != checksum:
                    raise ValueError("Changed vector cache")
                self._passages[key] = v

    def passages(self, texts):
        return [json.loads(self._passages[sha256(t.encode()).hexdigest()]) for t in texts]


@contextmanager
def temporary(bundle=None, *, vector=True):
    bundle = bundle or snapshot.load()
    pack = bundle.pack
    encoder = CachedEncoder() if vector else None
    with disposable() as dsn:
        settings = Settings(dsn=dsn, schema="engine_v05")
        with database(settings, max_size=4) as pool:
            with pool.connection() as conn:
                if conn.execute("SHOW listen_addresses").fetchone()["listen_addresses"]:
                    raise RuntimeError("Expected a private socket")
                migrate(conn, settings.schema)
                publish(conn, pack, encoder)
                conn.execute("ANALYZE atlas_game, atlas_unit, atlas_source, atlas_edge")
                edition, mode = pin(conn, pack)
                if mode != (MODEL_REV if vector else "lexical"):
                    raise ValueError("Different retrieval mode")
            yield release.SnapshotLibrary(
                pack,
                edition,
                encoder,
                pool,
                grades=bundle.grades,
                highlights=interactions.load(pack),
            )


def original(lib):
    return Library(lib.pack, lib.edition, lib.encoder, lib.pool, lib.reviews)


def views(lib):
    plans = read(EFFECTS / "plans.json")
    rows = {}
    for q, prompt in public_makers().items():
        req, plan, retained, _ = restore(lib.pack, prompt, plans[q])
        begin = perf_counter()
        pool = research(lib, req, plan, retained, 1, reviews=ReviewState())
        context = writer_input(req, [], plan.intent, retained, pool.scope, None)
        offered = offer(lib.pack, pool.candidates(lib), context, ReviewState())
        rows[q] = dict(
            phrases=pool.phrases,
            lexical=[r.lexical for r in pool.rankings],
            vector=[r.vector for r in pool.rankings],
            offered=[r.key for r in offered],
            ms=round((perf_counter() - begin) * 1000, 3),
        )
    return rows


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--reuse-installed", action="store_true")
    args = ap.parse_args()
    prepare(existing=args.reuse_installed)
    with temporary() as lib:
        print("Vector snapshot", lib.edition, flush=True)
        write(ROOT / "vectors-original.json", views(original(lib)))
        write(ROOT / "vectors-local.json", lookups(original(lib)))
        print("Complete")
