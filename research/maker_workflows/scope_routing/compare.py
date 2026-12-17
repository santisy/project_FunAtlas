"""Free the planner and try per-genre partial indexes on the earlier numeric workload."""

import argparse
from collections import Counter
from contextlib import ExitStack
from pathlib import Path
from time import perf_counter

import psycopg
from psycopg import sql

from research.maker_workflows.architecture.common import check, digest, fingerprint, read, save
from research.maker_workflows.effects.edition_replay import disposable
from research.maker_workflows.vector_backends import postgres
from research.maker_workflows.vector_backends.bench import Inputs, condition, run
from research.maker_workflows.vector_backends.workload import DATA, OUT

from .arrays import Tables

HERE = Path("research/maker_workflows/scope_routing")
BASE = Path(".cache/work/scope_routing")
REGISTER = BASE / "binding.json"


def manifest():
    check(
        read(OUT / "material.json") == {p.name: fingerprint(p) for p in DATA.iterdir()},
        "Changed workload",
    )
    paths = [HERE / name for name in ("arrays.py", "compare.py", "protocol.md", "evaluate.py")]
    paths.extend([OUT / "material.json", OUT / "versions.json", OUT / "fixed.json"])
    paths.extend(Path(k) for k in read(OUT / "versions.json") if k != "inputs")
    return {str(p): fingerprint(p) for p in paths}


def verify():
    check(read(REGISTER) == manifest(), "Changed experiment")
    return digest(read(REGISTER))


def add_partial(db, data, *, add):
    sizes = []
    start = perf_counter()
    for genre in sorted(set(map(int, data.genre))):
        name = "cohort_" + str(genre)
        if add:
            db.execute(
                sql.SQL(
                    "CREATE INDEX {} ON records USING hnsw(embedding vector_cosine_ops) WHERE genre={}"
                ).format(sql.Identifier(name), sql.Literal(genre))
            )
            sizes.append(db.execute("SELECT pg_relation_size(%s)", (name,)).fetchone()[0])
        else:
            db.execute(sql.SQL("DROP INDEX {}").format(sql.Identifier(name)))
    return dict(build=perf_counter() - start, bytes=sum(sizes))


def describe(node):
    return [
        node.get("Index Name", node["Node Type"]),
        *(x for child in node.get("Plans", []) for x in describe(child)),
    ]


def classify(names):
    if "corpus_hnsw" in names:
        return "global_hnsw"
    if any(v.startswith("cohort_") for v in names):
        return "genre_hnsw"
    if "records_game" in names or "records_genre" in names:
        return "scalar"
    return "scan"


def routes(stack, dsn, data, *, partial):
    paths = {}
    plans = {}
    counts = {}
    for width in (40, 160, 512) if partial else (40, 160):
        c = stack.enter_context(psycopg.connect(dsn, autocommit=True, prepare_threshold=None))
        name = ("sliced" if partial else "auto") + str(width)
        c.execute("SET max_parallel_workers_per_gather=0")
        c.execute("SET default_transaction_read_only=on")
        if width != 40:
            c.execute(sql.SQL("SET hnsw.ef_search={}").format(sql.Literal(width)))
            c.execute("SET hnsw.iterative_scan=strict_order")
        opts = ["enable_seqscan", "enable_bitmapscan", "enable_sort", "enable_indexscan"]
        check(all(c.execute("SHOW " + k).fetchone()[0] == "on" for k in opts), "Planner restricted")
        proof = {}
        uses = Counter()
        for job in data.jobs:
            scope = condition(job)
            if scope not in proof:
                rows = postgres.execute(c, data, job, explain=True)
                proof[scope] = describe(rows[0][0]["Plan"])
            uses[job["label"] + "/" + classify(proof[scope])] += 1
        paths[name] = lambda j, conn=c: postgres.execute(conn, data, j)
        plans[name] = proof
        counts[name] = dict(uses)
    return paths, plans, counts


def main(rep):
    seed = verify()
    inputs = Inputs(DATA)
    start = perf_counter()
    planes = Tables(inputs)
    setup = dict(seconds=perf_counter() - start, bytes=planes.bytes)
    results = dict(ranks={}, times={}, plans={}, counts={})
    with disposable() as dsn, psycopg.connect(dsn, autocommit=True) as db:
        pg = postgres.build(db, inputs)
        for partial in (True, False) if rep else (False, True):
            if partial:
                prepared = add_partial(db, inputs, add=True)
            elif rep:
                add_partial(db, inputs, add=False)
            with ExitStack() as stack:
                handles, plans, counts = routes(stack, dsn, inputs, partial=partial)
                if partial:
                    handles.update(
                        numpy=inputs.scan, global_filter=planes.global_filter, scoped=planes.scoped
                    )
                payload = run(inputs, handles, rep)
                for k, items in dict(**payload, plans=plans, counts=counts).items():
                    check(set(results[k]).isdisjoint(items), "Repeated treatment")
                    results[k].update(items)
                print(rep, partial, counts, flush=True)
    save(BASE / f"run-{rep}.json", dict(**results, plane=setup, partial=prepared, pg=pg, seed=seed))
    print("Completed", rep, digest(results["ranks"]), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("seal", "check", "0", "1"))
    action = parser.parse_args().action
    if action == "seal":
        save(REGISTER, manifest())
        print("Registered", verify())
    elif action == "check":
        print(verify())
    else:
        main(int(action))
