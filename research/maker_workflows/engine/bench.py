"""Replay prior public requests against a private, temporary PostgreSQL index."""

import csv
import json
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from time import perf_counter

from funatlas.config import Settings
from funatlas.db import database, migrate
from funatlas.studio import release, snapshot
from funatlas.studio.channel_search import EvidenceQuery, search
from funatlas.studio.design_dialogue import research
from funatlas.studio.indexing import publish
from funatlas.studio.revision_types import ReviewState
from funatlas.studio.service import Library, pin
from research.maker_workflows.effects.edition_replay import disposable, results
from research.maker_workflows.effects.public_replay import restore
from scripts.studio.field.depth_questions import questions as depth
from scripts.studio.reference_questions import questions as control

# Locks must survive extraction into another project root.
HERE = Path("research/maker_workflows/engine")
ROOT = Path(".cache/work/engine")
EFFECTS = Path(".cache/work/effects")


def read(path):
    return json.loads(path.read_bytes())


def write(path, data):
    path.write_text(
        json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    )


def public_makers():
    path = Path("research/evidence_loop/prospective/maker.tsv")
    with path.open(encoding="utf-8", newline="") as f:
        return {
            row["id"]: {k: row[k] for k in ("question", "genre")}
            for row in csv.DictReader(f, delimiter="\t")
        }


def local_queries(pack):
    for item in depth():
        yield (
            item["id"],
            EvidenceQuery(query=item["question"], channel="review", limit=8),
            item["key"],
        )
    for item in control(pack):
        yield (
            item["id"],
            EvidenceQuery(query=(item["history"] + " " + item["question"]).strip(), limit=8),
            item["key"],
        )
    for q, item in public_makers().items():
        yield (
            q,
            EvidenceQuery(query=item["question"], channel="players", genre=item["genre"], limit=8),
            None,
        )


@contextmanager
def temporary() -> Iterator[release.SnapshotLibrary]:
    with disposable() as dsn:
        settings = Settings(dsn=dsn, schema="engine")
        bundle = snapshot.load()
        pack = bundle.pack
        with database(settings, max_size=2) as pool:
            with pool.connection() as conn:
                if conn.execute("SHOW listen_addresses").fetchone()["listen_addresses"]:
                    raise RuntimeError("This experiment requires a socket-only cluster")
                migrate(conn, settings.schema)
                publish(conn, pack, None)
                conn.execute("ANALYZE atlas_game, atlas_unit, atlas_source, atlas_edge")
                edition, mode = pin(conn, pack)
            if mode != "lexical":
                raise ValueError("Unexpected encoder")
            yield release.SnapshotLibrary(pack, edition, None, pool, grades=bundle.grades)


def baseline(lib: Library, plans, saved):
    if lib.edition != saved["edition"]:
        raise ValueError("Index drift")
    reference = {}
    for q, prompt in public_makers().items():
        steps = restore(lib.pack, prompt, plans[q])
        request, plan, retained, _ = steps
        pool = research(lib, request, plan, retained, 1, reviews=ReviewState())
        before = results(lib, steps)
        if before != saved["cases"][q]:
            raise ValueError("Prior ranks changed for " + q)
        reference[q] = dict(
            lists=before, phrases=pool.phrases, lexical=[r.lexical for r in pool.rankings]
        )
    return reference


def lookups(lib: Library, query=search):
    rows = {}
    for q, filters, target in local_queries(lib.pack):
        start = perf_counter()
        page = query(lib, filters)
        ms = (perf_counter() - start) * 1000
        rows[q] = dict(
            request=filters.model_dump(mode="json"),
            apps=page.apps,
            keys=[r.key for r in page.results],
            target=target,
            ms=round(ms, 3),
        )
    return rows


if __name__ == "__main__":
    with temporary() as lib:
        queries = lookups(Library(lib.pack, lib.edition, lib.encoder, lib.pool))
        write(ROOT / "lookup-before.json", queries)
        print("Local requests", len(queries), flush=True)
        base = baseline(lib, read(EFFECTS / "plans.json"), read(EFFECTS / "editions.json")["v05"])
        write(ROOT / "before.json", base)
        print("Consultation plans", len(base))
