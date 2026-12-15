"""Exercise invalidation, publication and rollback on synthetic edits in a disposable schema."""

import argparse
import json
import shutil
import tempfile
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from psycopg import sql

from funatlas.config import Settings
from funatlas.db import database, migrate
from funatlas.embedding import Encoder
from funatlas.studio.catalog import BUNDLE
from funatlas.studio.discovery import inspect
from funatlas.studio.indexing import publish
from funatlas.studio.pack import load
from funatlas.studio.revision import diff
from funatlas.studio.service import open_library, pin

from .audit import require

TARGET = "grid-patch05-c"


def edited(root, field):
    target = root / field
    shutil.copytree(BUNDLE, target)
    path = target / "notes.jsonl"
    lines = path.read_text().splitlines(keepends=True)
    for i, line in enumerate(lines):
        item = json.loads(line)
        if item["key"] == TARGET:
            item[field] += " Synthetic revision test."
            lines[i] = json.dumps(item, ensure_ascii=False, separators=(",", ":")) + "\n"
            break
    path.write_text("".join(lines))
    return load(target)


def run():
    settings = Settings(schema=f"atlas_revision_test_{uuid4().hex}")
    encoder = Encoder(settings.cache)
    base = load()
    events = []
    with (
        tempfile.TemporaryDirectory() as tmp,
        database(settings) as pool,
        pool.connection() as conn,
    ):
        migrate(conn, settings.schema)
        try:

            def publish_case(name, source):
                start = perf_counter()
                r = publish(conn, source, encoder)
                events.append(
                    {
                        "case": name,
                        "edition": r["edition"],
                        "new_vectors": r["new_vectors"],
                        "reused_edition": r["existing"],
                        "seconds": round(perf_counter() - start, 4),
                    }
                )
                return r["edition"]

            original = publish_case("initial", base)
            publish_case("unchanged", base)
            with open_library(settings) as old:
                frozen = inspect(old, original, [TARGET])
                for field in ("limit", "statement"):
                    proposal = edited(Path(tmp), field)
                    delta = diff(base, proposal)
                    require(
                        delta.changed_keys == [TARGET] and delta.review_plans == ["opening"],
                        "Unexpected study impact",
                    )
                    selected = publish_case(field, proposal)
                    events[-1]["review"] = delta.review_plans
                    require(
                        events[-1]["new_vectors"]
                        == delta.passages_requiring_encoding
                        == int(field == "statement"),
                        "Bad vector reuse",
                    )
                    require(
                        pin(conn, proposal)[0] == selected, "New reader did not see new edition"
                    )
                    require(inspect(old, original, [TARGET]) == frozen, "Existing reader drifted")
                    try:
                        pin(conn, base)
                    except RuntimeError:
                        pass
                    else:
                        raise ValueError("Stale files paired with new index")
                    require(publish_case("restore", base) == original, "Rollback failed")
                with conn.transaction(force_rollback=True):
                    conn.execute(
                        "UPDATE atlas_unit SET body_hash='damaged' WHERE edition=%s AND key=%s",
                        (original, TARGET),
                    )
                    try:
                        pin(conn, base)
                    except ValueError as exc:
                        require(str(exc) == "Index projection changed", "Unexpected health check")
                    else:
                        raise ValueError("Unchanged row count concealed a changed passage")
                require(pin(conn, base)[0] == original, "Rolled-back edit survived")
        finally:
            conn.execute(
                sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(settings.schema))
            )
    return dict(
        scope="Synthetic single-field edits in an isolated schema. Same real encoder. No source acquisition or production updates.",
        note=TARGET,
        events=events,
        existing_reader_pinned=True,
        mixed_edition_blocked=True,
        same_count_corruption_rejected=True,
        original_reactivated=True,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    dest = p.parse_args().out
    if dest.exists():
        p.error("Use a fresh receipt path")
    result = run()
    dest.parent.mkdir(exist_ok=True, parents=True)
    with dest.open("x") as f:
        f.write(json.dumps(result, indent=2) + "\n")
    print([(e["case"], e["new_vectors"]) for e in result["events"]])
