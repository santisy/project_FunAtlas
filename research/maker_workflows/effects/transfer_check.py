"""Replay two previous approved research editions independently, off the serving path."""

import os

from funatlas.config import Settings
from funatlas.db import database, migrate
from funatlas.studio.indexing import publish
from funatlas.studio.service import Library, pin
from funatlas.studio.updates import apply, decode
from research.evidence_loop.editions import HERE, parent
from research.evidence_loop.meter import read

from .edition_replay import disposable, plan, results
from .replay import corpus, requests

SETS = {"other": "development", "same": "prospective"}


def supplement(state, name):
    root = HERE / SETS[name]
    decision = read(root / "admission.json")
    add = decode((root / "update.json").read_bytes())
    pack = apply(state, add).pack
    if (
        pack.revision != decision["update"]
        or state.pack.revision != decision["parent"]
        or pack.notes.keys() - state.pack.notes.keys()
        != {r["key"] for r in decision["decisions"] if r["admitted"]}
    ):
        raise ValueError("Unverified research-only archive")
    return pack


def editions():
    state, release = corpus()
    return {"v04": state.pack, "v05": release, **{k: supplement(state, k) for k in SETS}}


def evaluate():
    if any(os.getenv(k) for k in ("DEEPSEEK_API_KEY", "FUNATLAS_PROJECT", "FUNATLAS_UPDATE")):
        raise ValueError("Unexpected provider or project")
    state = parent()
    rows = requests(False)
    plans = {r["id"]: plan(r, state.pack) for r in rows}
    output = {}
    with disposable() as dsn:
        for arm in SETS:
            pack = supplement(state, arm)
            settings = Settings(dsn=dsn, schema=f"replay_{arm}")
            with database(settings, max_size=1) as pool:
                with pool.connection() as conn:
                    if conn.execute("SHOW listen_addresses").fetchone()["listen_addresses"] != "":
                        raise ValueError("Expected a local socket")
                    migrate(conn, settings.schema)
                    publish(conn, pack, None)
                    edition, mode = pin(conn, pack)
                    if mode != "lexical":
                        raise ValueError("Unexpected retrieval mode")
                lib = Library(pack, edition, None, pool)
                ordered = {q: results(lib, initial) for q, initial in plans.items()}
                output[arm] = dict(edition=edition, revision=pack.revision, cases=ordered)
            print(arm, edition, len(ordered))
    return output
