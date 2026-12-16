"""Build an isolated pgvector schema from a verified parent. Never retarget the parent."""

import argparse
from dataclasses import replace
from pathlib import Path

from psycopg import sql

from funatlas.config import Settings
from funatlas.db import database, migrate
from funatlas.embedding import Encoder
from funatlas.studio.indexing import publish
from funatlas.studio.retrieval import rank
from funatlas.studio.service import Library, pin
from funatlas.studio.updates import apply, decode, digest

from .editions import HERE, parent
from .meter import exclusive, read


def schema(revision):
    return "funatlas_trial_" + revision[:16]


def install(dest: Path):
    settings = Settings()
    state = parent()
    delta = decode((dest / "update.json").read_bytes())
    if digest(delta) != read(dest / "admission.json")["update"]:
        raise ValueError("Review target drift")
    child = apply(state, delta).pack
    isolated = replace(settings, schema=schema(child.revision))
    if isolated.schema == settings.schema:
        raise ValueError("An isolated namespace is required")
    encoder = Encoder(settings.cache)
    with database(settings, read_only=True) as original, original.connection() as source:
        before = pin(source, state.pack)
        with database(isolated) as pool, pool.connection() as db:
            exists = db.execute(
                "SELECT to_regnamespace(%s) AS dest", (isolated.schema,)
            ).fetchone()["dest"]
            if not exists:
                with db.transaction():
                    migrate(db, isolated.schema)
                    for name in (
                        "atlas_edition",
                        "atlas_game",
                        "atlas_source",
                        "atlas_unit",
                        "atlas_edge",
                    ):
                        db.execute(
                            sql.SQL("INSERT INTO {} SELECT * FROM {}.{} WHERE edition=%s").format(
                                sql.Identifier(isolated.schema, name),
                                sql.Identifier(settings.schema),
                                sql.Identifier(name),
                            ),
                            (before[0],),
                        )
                    metadata = publish(db, child, encoder)
                    db.execute("ANALYZE atlas_game, atlas_unit, atlas_source, atlas_edge")
                    print("New vectors", metadata["new_vectors"])
            edition, version = pin(db, child)
            if version != before[1]:
                raise ValueError("Encoder changed")
            lib = Library(child, edition, encoder, pool)
            positions = {}
            for row in delta.observations:
                key = row.note.key
                hit = rank(db, lib, row.note.statement, study=False, apps=[row.app])
                positions[key] = {
                    "lexical": hit.lexical.index(key) + 1,
                    "vector": hit.vector.index(key) + 1,
                }
        if before != pin(source, state.pack):
            raise ValueError("The parent changed")
    return {"parent": before[0], "child": edition, "encoder": version, "positions": positions}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sample", choices=("development", "prospective", "recovery"))
    args = parser.parse_args()
    dest = HERE / args.sample
    report = install(dest)
    path = dest / "index-check.json"
    if not path.exists():
        exclusive(path, report)
    if read(path) != report:
        raise ValueError("Retrieval probe changed")
    print("Verified", len(report["positions"]), "new records and unchanged parent.")
