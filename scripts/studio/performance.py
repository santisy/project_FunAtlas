"""Local latency and execution-count audit. Results depend on the host and server version."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from math import ceil
from pathlib import Path
from statistics import median
from time import perf_counter

from psycopg import sql

from funatlas.config import Settings
from funatlas.studio.consult import Question, consult
from funatlas.studio.discovery import Browse, browse, page_query
from funatlas.studio.examples import Filter, find
from funatlas.studio.service import open_library

REFERENCE = Path(__file__).with_name("reference") / "all_matches.sql"
CASES = [
    Browse(),
    Browse(depth="focus"),
    Browse(tag="Poker"),
    Browse(phase="shop"),
    Browse(operator="cap"),
    Browse(limit=20, offset=80),
    Browse(title="no such title"),
    Browse(offset=8000),
    Browse(topic="draft"),
    Browse(tag="Card Battler", limit=1),
]


def args(lib, f):
    tags = {v: k for k, v in lib.pack.facets.items()}
    return dict(
        edition=lib.edition,
        app=f.app,
        members=None,
        focus=sorted(lib.pack.focus),
        tag=tags.get(f.tag),
        topic=f.topic,
        phase=f.phase,
        op=f.operator,
        narrow=bool(f.topic or f.phase or f.operator),
        term=f.title or "",
        depth=f.depth,
        limit=f.limit,
        offset=f.offset,
    )


def fingerprint(total, facets, games):
    return sha256(json.dumps([total, facets, games], sort_keys=True).encode()).hexdigest()


def original(lib, filters):
    with lib.read() as conn:
        rows = conn.execute(sql.SQL(REFERENCE.read_text()), args(lib, filters)).fetchall()
    subset = rows[filters.offset : filters.offset + filters.limit]
    facets = {
        v: sum(k in lib.pack.catalog[r["app"]].tags for r in rows)
        for k, v in lib.pack.facets.items()
    }
    return fingerprint(
        len(rows), facets, [[r["app"], r["keys"] or [], r["anchors"], r["leads"]] for r in subset]
    )


def paged(lib, filters):
    page = browse(lib, filters)
    return fingerprint(
        page.total, page.facets, [[r.app, r.matched_keys, r.anchors, r.leads] for r in page.games]
    )


def inspect_plans(lib):
    """EXPLAIN an explicit generic and custom plan under fixed scalar arguments."""
    out = {}
    for name, statement in [
        ("all_matches", sql.SQL(REFERENCE.read_text())),
        ("paged", page_query(tuple(lib.pack.facets))),
    ]:
        with lib.read() as conn:
            # Render fixed SQL placeholders into numbered PostgreSQL PREPARE parameters.
            text = statement.as_string(conn)
            values = args(lib, Browse())
            order = sorted(k for k in values if f"%({k})s" in text)
            for pos, k in enumerate(order, 1):
                text = text.replace(f"%({k})s", f"${pos}")
            params = sql.SQL(",").join(sql.Literal(values[k]) for k in order)
            stmt = sql.SQL("EXPLAIN (ANALYZE, FORMAT JSON) EXECUTE atlas_latency ({})").format(
                params
            )
            conn.execute(sql.SQL("PREPARE atlas_latency AS ") + sql.SQL(text))
            try:
                plans = {}
                for mode in ("force_custom_plan", "force_generic_plan"):
                    conn.execute(sql.SQL("SET LOCAL plan_cache_mode={}").format(sql.Literal(mode)))
                    result = conn.execute(stmt).fetchone()["QUERY PLAN"][0]

                    def flatten(node):
                        yield node
                        for child in node.get("Plans", []):
                            yield from flatten(child)

                    nodes = list(flatten(result["Plan"]))
                    plans[mode] = {
                        "execution_ms": result["Execution Time"],
                        "aggregate_loops": [
                            v["Actual Loops"] for v in nodes if v["Node Type"] == "Aggregate"
                        ],
                        "join_types": [v["Node Type"] for v in nodes if v.get("Join Type")],
                    }
                out[name] = plans
            finally:
                conn.execute("DEALLOCATE atlas_latency")
    return out


def summary(times):
    return dict(
        n=len(times),
        p50_ms=round(median(times), 3),
        p95_ms=round(sorted(times)[ceil(len(times) * 0.95) - 1], 3),
    )


def compare(lib):
    rows = []
    for case in CASES:
        hashes = set()
        record = {"filters": case.model_dump(exclude_defaults=True)}
        for fn in (original, paged):
            timings = []
            for _ in range(10):
                start = perf_counter()
                digest = fn(lib, case)
                timings.append((perf_counter() - start) * 1000)
                hashes.add(digest)
            record[fn.__name__] = summary(timings[1:])
        if len(hashes) != 1:
            raise ValueError("Catalog optimization changed keys, ordering or counts")
        rows.append({**record, "output_sha256": next(iter(hashes))})
    return rows


def workload(lib):
    q = Question(query="How do energy costs affect an unplayable opening hand?")
    f = Filter(query="a specific card needed for a combo", match="semantic")

    def query(i):
        start = perf_counter()
        match i % 3:
            case 0:
                response = consult(lib, q)
            case 1:
                response = find(lib, f)
            case _:
                response = browse(lib, Browse(tag="Poker"))
        return (perf_counter() - start) * 1000, sha256(
            response.model_dump_json().encode()
        ).hexdigest()

    reference = [query(i)[1] for i in range(3)]
    trials = []
    for workers in (1, 4):
        with ThreadPoolExecutor(max_workers=workers) as pool:
            start = perf_counter()
            calls = list(pool.map(query, range(60)))
            elapsed = perf_counter() - start
        if any(out != reference[i % 3] for i, (_, out) in enumerate(calls)):
            raise ValueError("Read instability")
        trials.append(
            dict(
                workers=workers,
                requests_per_second=round(len(calls) / elapsed, 2),
                **summary([ms for ms, _ in calls]),
            )
        )
    return trials


def benchmark():
    with open_library(Settings()) as lib:
        if not lib.encoder:
            raise ValueError("Load the vector edition first.")
        with lib.read() as c:
            server = c.info.server_version
        catalog = compare(lib)
        return dict(
            edition=lib.edition,
            postgres_version=server,
            filters=catalog,
            plans=inspect_plans(lib),
            service=workload(lib),
            method="One host. Ten runs per filter, drop the first, compare exact ordered keys and all facet counts. Explicit plan probes use one unfiltered call each. Service cycles three warm public inputs over 60 in-process requests with a three-connection pool. No web or model calls. Timings are descriptive.",
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    dest = parser.parse_args().out
    if dest.exists():
        parser.error("Use a fresh output path")
    report = benchmark()
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("x") as fp:
        fp.write(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"plans": report["plans"], "service": report["service"]}))
