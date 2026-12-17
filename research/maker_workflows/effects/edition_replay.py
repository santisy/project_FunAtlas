"""Measure actual initial consultation lists in an isolated, disposable lexical database."""

import os
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path

from funatlas.config import Settings
from funatlas.db import database, migrate
from funatlas.studio.account_answer import accepts, shortlist
from funatlas.studio.account_terms import decompose
from funatlas.studio.design_dialogue import offer, research, writer_input
from funatlas.studio.engine import Request
from funatlas.studio.indexing import publish
from funatlas.studio.revision_types import ReviewState
from funatlas.studio.service import Library, pin
from funatlas.studio.source_review import interpret
from research.evidence_loop.meter import Tape, read

from .replay import corpus, requests


@contextmanager
def disposable():
    pg = Path(subprocess.check_output(["pg_config", "--bindir"], text=True).strip())
    with tempfile.TemporaryDirectory(prefix="fa-effect-", dir="/tmp") as folder:

        def execute(name, *args):
            subprocess.run(
                [str(pg / name), *args],
                stdin=subprocess.DEVNULL,
                check=True,
                stdout=subprocess.DEVNULL,
                env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"},
            )

        data = str(Path(folder) / "db")
        execute(
            "initdb",
            "-D",
            data,
            "-E",
            "UTF8",
            "--locale=C.UTF-8",
            "--auth-local=peer",
            "--auth-host=reject",
            "--no-sync",
        )
        command = ("-D", data, "-w", "-l", str(Path(folder) / "local.log"))
        execute("pg_ctl", *command, "-o", f"-k {folder} -c listen_addresses='' -c ssl=off", "start")
        try:
            yield f"host={folder} dbname=postgres"
        finally:
            execute("pg_ctl", *command, "-m", "fast", "stop")


def plan(row, pack):
    root = Path(".cache/v05/prospective/accounts") / row["id"]
    request = Request(question=row["question"], genre=row["genre"], channel="players")
    planner = Tape(root / "common-plan", "questions", live=None)
    idea, retained = interpret(planner, [], request, [], pack)
    planner.complete()
    terms = Tape(root / "terms", "survey", live=None)
    facets = decompose(terms, [], row["question"])
    terms.complete()
    if facets.model_dump() != read(root / "terms.json"):
        raise ValueError("Archived decomposition changed")
    return request, idea, retained, facets


def results(lib, steps):
    request, idea, retained, facets = steps
    reviews = ReviewState()
    pool = research(lib, request, idea, retained, 1, reviews=reviews)
    context = writer_input(request, [], idea.intent, retained, pool.scope, None)
    standard = offer(lib.pack, pool.candidates(lib), context, reviews)
    if not accepts(context) or idea.draw:
        raise ValueError("Unexpected routing or calculation")
    checked, _ = shortlist(lib, pool, reviews, facets, request.question)
    if any(
        r.genre != request.genre or r.source not in {"discussion", "review"}
        for r in standard + checked
    ):
        raise ValueError("Out of scope")
    return {"standard": [r.key for r in standard], "checked": [r.key for r in checked]}


def evaluate():
    if any(os.getenv(k) for k in ("DEEPSEEK_API_KEY", "FUNATLAS_PROJECT", "FUNATLAS_UPDATE")):
        raise ValueError("Remove provider and project settings for this local test")
    old, new = corpus()
    rows = requests(False)
    plans = {r["id"]: plan(r, old.pack) for r in rows}
    output = {}
    with disposable() as dsn:
        for arm, pack in (("v04", old.pack), ("v05", new)):
            settings = Settings(dsn=dsn, schema=f"compare_{arm}")
            with database(settings, max_size=1) as pool:
                with pool.connection() as conn:
                    if conn.execute("SHOW listen_addresses").fetchone()["listen_addresses"] != "":
                        raise ValueError("Expected a socket-only disposable instance")
                    migrate(conn, settings.schema)
                    publish(conn, pack, None)
                    edition, mode = pin(conn, pack)
                    if mode != "lexical":
                        raise ValueError("Unexpected encoder")
                lib = Library(pack, edition, None, pool)
                ordered = {r["id"]: results(lib, plans[r["id"]]) for r in rows}
                output[arm] = dict(edition=edition, revision=pack.revision, cases=ordered)
            print(arm, edition, len(ordered))
    return output
