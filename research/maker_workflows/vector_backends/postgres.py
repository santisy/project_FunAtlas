"""Isolated pgvector exact and two graph searches. The entire cluster is temporary."""

import argparse
import json
from contextlib import ExitStack
from time import perf_counter

import psycopg
from psycopg import sql

from research.maker_workflows.architecture.common import check, digest, save
from research.maker_workflows.effects.edition_replay import disposable

from .bench import Inputs, condition, run
from .workload import DATA, OUT


def vector(v):
    return json.dumps(v.tolist(), separators=(",", ":"), allow_nan=False)


def execute(c, inputs, j, *, explain=False):
    statement = sql.SQL(
        "SELECT row_num FROM records WHERE {} ORDER BY embedding <=> %s::vector LIMIT 40"
    ).format(sql.SQL(condition(j)))
    if explain:
        statement = sql.SQL("EXPLAIN (FORMAT JSON) ") + statement
    cursor = c.execute(statement, (vector(inputs.request(j)),))
    return [t[0] for t in cursor]


def build(db, inputs):
    check(db.execute("SHOW listen_addresses").fetchone()[0] == "", "No network listeners")
    db.execute("CREATE EXTENSION vector")
    version = db.execute("SELECT extversion FROM pg_extension WHERE extname = 'vector'").fetchone()[
        0
    ]
    check(version == "0.8.0", "Unexpected vector version")
    db.execute("SET maintenance_work_mem='256MB'")
    db.execute("SET max_parallel_maintenance_workers=0")
    start = perf_counter()
    db.execute(
        "CREATE TABLE records(row_num int, genre int, game int, allowed int, embedding vector(384))"
    )
    with db.cursor() as cr, cr.copy("COPY records FROM STDIN") as cp:
        for i, row in enumerate(inputs.docs):
            cp.write_row(
                (i, int(inputs.genre[i]), int(inputs.game[i]), int(inputs.live[i]), vector(row))
            )
    db.execute("CREATE INDEX records_game ON records (game)")
    db.execute("CREATE INDEX records_genre ON records (genre)")
    db.execute("ANALYZE records")
    load = perf_counter() - start
    start = perf_counter()
    db.execute("CREATE INDEX corpus_hnsw ON records USING hnsw(embedding vector_cosine_ops)")
    db.execute("ANALYZE records")
    built = perf_counter() - start
    meta = dict(
        pg=db.info.server_version,
        vector=version,
        load=load,
        build=built,
        graph=db.execute("SELECT pg_relation_size('corpus_hnsw')").fetchone()[0],
        table=db.execute("SELECT pg_total_relation_size('records')").fetchone()[0],
    )
    print("Built", meta, flush=True)
    return meta


def readers(stack, dsn, inputs):
    connections = {}
    proof = {}
    for name in ("pg_scan", "pg_40", "pg_160"):
        c = stack.enter_context(psycopg.connect(dsn, autocommit=True, prepare_threshold=None))
        c.execute("SET max_parallel_workers_per_gather=0")
        c.execute("SET default_transaction_read_only=on")
        if name == "pg_scan":
            # Disable ordered ANN index scans. Bitmap scans on the scalar filters remain available.
            c.execute("SET enable_indexscan=off")
        else:
            c.execute("SET enable_seqscan=off")
            c.execute("SET enable_bitmapscan=off")
            c.execute("SET enable_sort=off")
            if name == "pg_160":
                c.execute("SET hnsw.ef_search=160")
                c.execute("SET hnsw.iterative_scan=strict_order")
        plans = {}
        for j in inputs.jobs:
            tag = j["label"]
            if tag in plans:
                continue
            instance = execute(c, inputs, j, explain=True)
            check(("corpus_hnsw" in str(instance)) == (name != "pg_scan"), "Unexpected query plan")
            plans[tag] = instance
        proof[name] = plans
        connections[name] = c
    return connections, proof


def main(rep, short):
    inputs = Inputs(DATA)
    with disposable() as dsn, ExitStack() as stack:
        db = stack.enter_context(psycopg.connect(dsn, autocommit=True))
        meta = build(db, inputs)
        handles, plans = readers(stack, dsn, inputs)
        paths = {n: (lambda j, c=c: execute(c, inputs, j)) for n, c in handles.items()}
        data = run(inputs, dict(numpy=inputs.scan, **paths), rep, short=short)
    tag = "pg-pilot" if short else "pg"
    save(OUT / f"{tag}-{rep}.json", dict(meta=meta, plans=plans, **data))
    print(tag, rep, digest(data["ranks"]))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=int, choices=(0, 1))
    p.add_argument("--pilot", action="store_true")
    args = p.parse_args()
    main(args.run, args.pilot)
