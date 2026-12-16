"""Measure vector search trade-offs without modifying the production index or consulting a model."""

import argparse
import json
import statistics
import time
from collections import Counter, defaultdict
from contextlib import contextmanager
from hashlib import sha256
from itertools import batched
from pathlib import Path

import numpy as np
import onnxruntime as ort

from funatlas.config import Settings
from funatlas.db import database
from funatlas.embedding import Encoder
from funatlas.encoder_assets import MODEL_REV
from funatlas.studio.indexing import edition_id, material
from funatlas.studio.service import pin, select_pack

from .field.audit import require, tsv
from .isolation import ROOT

QUESTIONS = ROOT / "eval/v02/evidence.tsv"
LIMIT = 40
REPEATS = 3
SEARCHES = ((40, "off"), (160, "off"), (160, "strict_order"))
SIZES = (1, 4, 8, 16, 32, 1)


def overlap(expected, observed, k):
    """Penalize missing neighbors. Short reference lists define their own maximum."""
    eligible = set(expected[:k])
    if not eligible:
        raise ValueError("No reference neighbors")
    return len(eligible & set(observed[:k])) / len(eligible)


def neighbors(vectors):
    scores = vectors @ vectors.T
    np.fill_diagonal(scores, -np.inf)
    return np.argsort(-scores, axis=1, kind="stable")[:, :5].tolist()


def passages(pack, size):
    return sorted(
        (d for d in material(pack) if d.app),
        key=lambda d: sha256(("funatlas-v04-embeddings/" + d.key).encode()).digest(),
    )[:size]


def encoder_probe(encoder, pack, size=384):
    chosen = passages(pack, size)
    encoder.passages([chosen[0].text])
    values = [d.text for d in chosen]
    rows = []
    base = None
    for k in SIZES:
        start = time.perf_counter()
        vectors = np.array([v for batch in batched(values, k) for v in encoder.passages(batch)])
        elapsed = time.perf_counter() - start
        ranks = neighbors(vectors)
        if base is None:
            base = vectors
            reference = ranks
        sims = (vectors * base).sum(axis=1)
        rows.append(
            {
                "batch": k,
                "seconds": round(elapsed, 3),
                "minimum_cosine": float(sims.min()),
                "mean_cosine": float(sims.mean()),
                "overlap_at_5": statistics.mean(
                    overlap(a, b, 5) for a, b in zip(reference, ranks, strict=True)
                ),
                "equal": bool(np.array_equal(vectors, base)),
            }
        )
    return {
        "records": size,
        "model": MODEL_REV,
        "onnxruntime": ort.__version__,
        "passages_sha256": sha256("/".join(d.body_hash for d in chosen).encode()).hexdigest(),
        "runs": rows,
    }


@contextmanager
def isolated(conn, edition):
    """The transaction owns its tables and indexes. Never write to atlas_unit."""
    with conn.transaction():
        conn.execute("SET LOCAL statement_timeout = '180s'")
        conn.execute("SET LOCAL maintenance_work_mem = '192MB'")
        conn.execute("SET LOCAL max_parallel_workers_per_gather = 0")
        conn.execute("SET LOCAL max_parallel_maintenance_workers = 0")
        conn.execute("SET LOCAL jit = off")
        conn.execute("SET LOCAL plan_cache_mode = force_custom_plan")
        conn.execute(
            """
          CREATE TEMP TABLE fa_recall ON COMMIT DROP AS
          SELECT key, app, embedding FROM atlas_unit
          WHERE edition=%s AND kind <> 'study' AND embedding IS NOT NULL
          ORDER BY key""",
            (edition,),
        )
        conn.execute("CREATE INDEX fa_scope ON pg_temp.fa_recall (app)")
        conn.execute("ANALYZE pg_temp.fa_recall")
        yield conn.execute("SELECT count(*) AS n FROM pg_temp.fa_recall").fetchone()["n"]


def timing(ms):
    return {
        "n": len(ms),
        "median_ms": round(statistics.median(ms), 3),
        "p95_ms": round(statistics.quantiles(ms, n=100, method="inclusive")[94], 3),
    }


def score(rankings, reference, elapsed):
    """Only the initial warm-up is excluded. Recompute overlap from stable neighbor IDs."""
    require(rankings.keys() == reference.keys() == elapsed.keys(), "Missing query observations")
    cases = []
    latencies = []
    for identifier, keys in rankings.items():
        ref = reference[identifier]
        times = elapsed[identifier]
        require(
            len(keys) == len(set(keys)) <= len(ref) <= LIMIT and len(ref) == len(set(ref)),
            "Duplicate or extra neighbor",
        )
        require(
            len(times) == REPEATS and all(type(t) is int and t > 0 for t in times),
            "Invalid query timings",
        )
        latencies.extend(t / 1e6 for t in times)
        cases.append(
            {
                "id": identifier,
                "reference": len(ref),
                "returned": len(keys),
                "overlap_at_5": overlap(ref, keys, 5),
                "overlap_at_40": overlap(ref, keys, LIMIT),
                "keys": keys,
                "elapsed_ns": times,
            }
        )
    summary = {
        "overlap_at_5": statistics.mean(r["overlap_at_5"] for r in cases),
        "overlap_at_40": statistics.mean(r["overlap_at_40"] for r in cases),
        "underfilled": sum(r["returned"] < r["reference"] for r in cases),
        "empty": sum(not r["returned"] for r in cases),
        **timing(latencies),
    }
    return {"summary": summary, "cases": cases}


def query_bench(conn, cases, *, filtered, approximate, truth):
    condition = " WHERE app = %(app)s" if filtered else ""
    # PostgreSQL only uses a vector index with the raw distance operator in ascending order.
    term = "embedding <=> %(vector)s::vector"
    statement = "SELECT key FROM pg_temp.fa_recall" + condition + " ORDER BY " + term
    if not approximate:
        statement += ", key"
    statement += " LIMIT 40"
    plan = conn.execute("EXPLAIN (FORMAT JSON) " + statement, cases[0]).fetchone()["QUERY PLAN"]
    ann = "fa_neighbors" in json.dumps(plan)
    require(ann == approximate, "The requested exact or approximate plan was not selected")
    elapsed = defaultdict(list)
    rankings = {}
    for turn in range(REPEATS + 1):
        for c in cases if turn % 2 else reversed(cases):
            start = time.perf_counter_ns()
            answer = conn.execute(statement, c).fetchall()
            if turn:
                duration = time.perf_counter_ns() - start
                elapsed[c["id"]].append(duration)
            keys = [row["key"] for row in answer]
            identifier = c["id"]
            require(rankings.setdefault(identifier, keys) == keys, "Unstable same-index query")
    if not approximate:
        truth.update(rankings)
    return score({c["id"]: rankings[c["id"]] for c in cases}, truth, elapsed)


def benchmark(conn, pack, edition, encoder):
    cases = [
        {"id": r["id"], "vector": json.dumps(encoder.query(r["query"])), "app": pack.apps[r["key"]]}
        for r in tsv(QUESTIONS)
    ]
    report = {
        "questions_sha256": sha256(QUESTIONS.read_bytes()).hexdigest(),
        "questions": len(cases),
        "neighbors": LIMIT,
        "repetitions": REPEATS,
        "postgresql": conn.info.server_version,
        "pgvector": conn.execute(
            "SELECT extversion FROM pg_extension WHERE extname='vector'"
        ).fetchone()["extversion"],
        "runs": {},
    }
    with isolated(conn, edition) as n:
        require(n == len(pack.apps), "The vector edition is incomplete")
        report["records"] = n
        references = {"all": {}, "one_title": {}}

        def run(name, approx):
            report["runs"][name] = {
                key: query_bench(
                    conn, cases, filtered=key == "one_title", approximate=approx, truth=truth
                )
                for key, truth in references.items()
            }

        run("exact", False)
        # Isolate HNSW filtering behavior from an optimizer choosing the B-tree.
        conn.execute("DROP INDEX pg_temp.fa_scope")
        start = time.perf_counter()
        conn.execute("""CREATE INDEX fa_neighbors ON pg_temp.fa_recall
            USING hnsw (embedding vector_cosine_ops) WITH (m=16, ef_construction=64)""")
        report["build_s"] = round(time.perf_counter() - start, 3)
        report["index_bytes"] = conn.execute(
            "SELECT pg_relation_size('pg_temp.fa_neighbors') AS n"
        ).fetchone()["n"]
        conn.execute("SET LOCAL enable_seqscan=off")
        for ef, mode in SEARCHES:
            conn.execute("SELECT set_config('hnsw.ef_search', %s, true)", (str(ef),))
            conn.execute("SELECT set_config('hnsw.iterative_scan', %s, true)", (mode,))
            run(f"hnsw-{ef}-{mode}", True)
    return report


def verify_search(report, apps, questions):
    """Check the evidence universe and recompute every reported search statistic."""
    targets = {row["id"]: apps[row["key"]] for row in questions}
    sizes = Counter(apps.values())
    require(
        report["records"] == len(apps)
        and report["neighbors"] == LIMIT
        and report["questions"] == len(targets) == len(questions)
        and report["repetitions"] == REPEATS,
        "Different search population",
    )
    runs = report["runs"]
    methods = ["exact", *(f"hnsw-{ef}-{mode}" for ef, mode in SEARCHES)]
    require(set(runs) == set(methods), "Missing search strategy")
    references = {}
    for name in methods:
        run = runs[name]
        require(set(run) == {"all", "one_title"}, "Missing scope")
        for scope, record in run.items():
            rows = record["cases"]
            require([r["id"] for r in rows] == list(targets), "Changed question order")
            rankings = {r["id"]: r["keys"] for r in rows}
            elapsed = {r["id"]: r["elapsed_ns"] for r in rows}
            for key, neighbors in rankings.items():
                app = targets[key]
                single = scope == "one_title"
                require(
                    all(k in apps and (not single or apps[k] == app) for k in neighbors),
                    "Neighbor outside query scope",
                )
                if name == "exact":
                    require(
                        len(neighbors) == min(LIMIT, sizes[app] if single else len(apps)),
                        "Incomplete reference",
                    )
            reference = references.setdefault(scope, rankings)
            require(score(rankings, reference, elapsed) == record, "Changed query measurements")


def verify_record(pack, result, *, probe=True):
    report = result["search"]
    require(
        result["dataset"] == pack.revision
        and result["edition"] == edition_id(pack, MODEL_REV)
        and report["questions_sha256"] == sha256(QUESTIONS.read_bytes()).hexdigest(),
        "Different index or benchmark questions",
    )
    verify_search(report, pack.apps, list(tsv(QUESTIONS)))
    if probe:
        sample = result["encoder"]
        chosen = passages(pack, 384)
        require(
            sample["model"] == MODEL_REV
            and sample["records"] == len(chosen) == 384
            and sample["passages_sha256"]
            == sha256("/".join(d.body_hash for d in chosen).encode()).hexdigest()
            and tuple(r["batch"] for r in sample["runs"]) == SIZES,
            "Different encoder sample",
        )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path)
    mode.add_argument("--verify", type=Path, help="Recompute the saved search metrics offline")
    p.add_argument(
        "--v03", action="store_true", help="Exercise the benchmark on the archived edition."
    )
    p.add_argument("--skip-encoder-probe", action="store_true")
    args = p.parse_args()
    pack = select_pack(current=args.v03, expanded=not args.v03)
    if args.verify:
        result = json.loads(args.verify.read_bytes())
        verify_record(pack, result, probe=not args.skip_encoder_probe)
        print("Verified", result["search"]["questions"], "queries on", pack.revision)
        return
    if args.out.exists():
        p.error("Choose a new result path")
    cfg = Settings()
    enc = Encoder(cfg.cache)
    with database(cfg, max_size=1) as pool, pool.connection() as conn:
        edition, model = pin(conn, pack)
        require(model == MODEL_REV, "Use the vector installation")
        result = {
            "edition": edition,
            "dataset": pack.revision,
            "search": benchmark(conn, pack, edition, enc),
        }
    if not args.skip_encoder_probe:
        result["encoder"] = encoder_probe(enc, pack)
    verify_record(pack, result, probe=not args.skip_encoder_probe)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x") as target:
        print(json.dumps(result, indent=2), file=target)
    for name, r in result["search"]["runs"].items():
        print(name, {key: v["summary"] for key, v in r.items()})


if __name__ == "__main__":
    main()
