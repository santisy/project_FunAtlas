"""Replay the first catalog query before and after ANALYZE on temporary index copies."""

import argparse
import json
from hashlib import sha256
from pathlib import Path
from time import perf_counter_ns

from psycopg import sql

from funatlas.config import Settings
from funatlas.db import database
from funatlas.encoder_assets import MODEL_REV
from funatlas.studio.discovery import Browse, browse, page_query, topic_coverage
from funatlas.studio.indexing import edition_id
from funatlas.studio.service import Library, open_library, pin, select_pack

from .field.audit import require

ORDER = (False, True, True, False, False, True)


def joins(plan):
    if "Join Type" in plan:
        yield plan["Node Type"]
    for child in plan.get("Plans", []):
        yield from joins(child)


def probe(conn, statement, values):
    plan = conn.execute(
        sql.SQL("EXPLAIN (FORMAT JSON) ") + statement, values, prepare=False
    ).fetchone()["QUERY PLAN"][0]["Plan"]
    start = perf_counter_ns()
    result = conn.execute(statement, values, prepare=False).fetchone()
    elapsed = (perf_counter_ns() - start) / 1e6
    return {
        "joins": list(joins(plan)),
        "ms": round(elapsed, 3),
        "games": result["total"],
        "response_sha256": sha256(json.dumps(result, sort_keys=True).encode()).hexdigest(),
    }


def measure(cfg, pack):
    """Use temporary tables to keep autovacuum from changing statistics mid-comparison."""
    samples = []
    with database(cfg, max_size=1) as pool, pool.connection() as conn:
        edition, _ = pin(conn, pack)
        statement = page_query(tuple(pack.facets))
        values = dict(
            edition=edition,
            app=None,
            members=None,
            tag=None,
            topic=None,
            phase=None,
            op=None,
            narrow=False,
            term="",
            depth="any",
            focus=sorted(pack.focus),
            limit=6,
            offset=0,
        )
        # An upgrade can start from perfectly accurate statistics for the old edition.
        for upgrade in ORDER:
            with conn.transaction(force_rollback=True):
                conn.execute("SET LOCAL statement_timeout='30s'")
                for table in ("atlas_game", "atlas_unit"):
                    target = sql.Identifier(table)
                    original = sql.Identifier(cfg.schema, table)
                    conn.execute(
                        sql.SQL("CREATE TEMP TABLE {} (LIKE {} INCLUDING INDEXES)").format(
                            target, original
                        )
                    )
                    insert = sql.SQL("INSERT INTO pg_temp.{} SELECT * FROM {}").format(
                        target, original
                    )
                    if upgrade:
                        conn.execute(insert + sql.SQL(" WHERE edition<>%s"), (edition,))
                        conn.execute(sql.SQL("ANALYZE pg_temp.{}").format(target))
                        conn.execute(insert + sql.SQL(" WHERE edition=%s"), (edition,))
                    else:
                        conn.execute(insert)
                before = probe(conn, statement, values)
                warm = probe(conn, statement, values)
                start = perf_counter_ns()
                conn.execute("ANALYZE pg_temp.atlas_game, pg_temp.atlas_unit")
                analyze_ms = (perf_counter_ns() - start) / 1e6
                after = probe(conn, statement, values)
                samples.append(
                    dict(
                        upgrade=upgrade,
                        before=before,
                        warm=warm,
                        after=after,
                        analyze_ms=round(analyze_ms, 3),
                    )
                )
        version = conn.info.server_version
    return dict(edition=edition, postgres=version, trials=samples)


def coverage_record(dataset, grid):
    by_source = {
        source: [n for column in topics.values() for n in column.values()]
        for source, topics in grid.items()
    }
    return {
        "dataset": dataset,
        "queries": sum(map(len, by_source.values())),
        "nonempty_by_channel": {
            source: sum(n > 0 for n in counts) for source, counts in by_source.items()
        },
        "coverage_sha256": sha256(json.dumps(grid, sort_keys=True).encode()).hexdigest(),
    }


def query_coverage(lib: Library):
    """Exercise the public browse path, including cells with no matching evidence."""
    expected = topic_coverage(lib.pack)
    observed = {}
    for source, grid in expected.items():
        observed[source] = {}
        for topic, column in grid.items():
            observed[source][topic] = {}
            for group, n in column.items():
                filters = Browse(genre=group, topic=topic, channel=source, limit=1)
                page = browse(lib, filters)
                require(
                    page.total == n and bool(page.games) == bool(n),
                    f"Coverage mismatch for {source}, {topic}, {group}",
                )
                observed[source][topic][group] = page.total
    return coverage_record(lib.pack.revision, observed)


def verify_record(pack, report):
    require(report["edition"] == edition_id(pack, MODEL_REV), "Wrong vector edition")
    samples = report["trials"]
    require(tuple(r["upgrade"] for r in samples) == ORDER, "Missing or reordered trial")
    results = [s[step] for s in samples for step in ("before", "warm", "after")]
    require(
        len({r["response_sha256"] for r in results}) == 1
        and all(r["games"] == len(pack.catalog) and r["ms"] > 0 for r in results)
        and all(s["analyze_ms"] > 0 for s in samples),
        "Catalog response changed or timing missing",
    )
    require(
        report["topic_check"] == coverage_record(pack.revision, topic_coverage(pack)),
        "Topic coverage changed",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path)
    mode.add_argument("--verify", type=Path, help="Check the trial and source counts offline")
    args = parser.parse_args()
    if args.verify:
        report = json.loads(args.verify.read_bytes())
        verify_record(select_pack(expanded=True), report)
        print("Verified", report["topic_check"]["queries"], "coverage queries")
        return
    if args.out.exists():
        parser.error("Choose a new result path")
    cfg = Settings()
    with open_library(cfg, expanded=True) as lib:
        report = measure(cfg, lib.pack)
        require(report["edition"] == lib.edition, "Index changed between connections")
        report["topic_check"] = query_coverage(lib)
        verify_record(lib.pack, report)
    with args.out.open("x") as file:
        print(json.dumps(report, indent=2), file=file)
    for sample in report["trials"]:
        print([sample[k]["ms"] for k in ("before", "warm", "after")])


if __name__ == "__main__":
    main()
