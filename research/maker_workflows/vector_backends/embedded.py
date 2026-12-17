"""No project imports. Runs only in a separate environment with numeric input files."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from time import perf_counter

import lancedb
import numpy as np
import pyarrow as pa
from bench import Inputs, condition, run
from lancedb.index import IvfFlat, IvfSq


def prepare(table, source, job, probes, refine):
    base = table.search(source.request(job)).distance_type("cosine")
    if job["label"] != "global":
        base = base.where(condition(job), prefilter=True)
    request = base.limit(40)
    if not probes:
        return request.bypass_vector_index()
    request = request.nprobes(probes)
    return request.refine_factor(refine) if refine else request


def index(inputs):
    start = perf_counter()
    db = lancedb.connect("/tmp/test")
    data = pa.table(
        dict(
            row_num=np.arange(len(inputs.genre), dtype=np.int32),
            genre=inputs.genre,
            game=inputs.game,
            allowed=inputs.live,
            vector=pa.FixedSizeListArray.from_arrays(inputs.docs.reshape(-1), 384),
        )
    )
    times = {}
    tables = {}
    for mode in ("IVF_FLAT", "IVF_SQ"):
        table = db.create_table(mode.lower(), data)
        writing = perf_counter() - start
        start = perf_counter()
        kind = IvfFlat if mode == "IVF_FLAT" else IvfSq
        table.create_index(
            "vector", config=kind(distance_type="cosine", num_partitions=64), replace=False
        )
        elapsed = perf_counter() - start
        indexes = table.list_indices()
        if len(indexes) != 1:
            raise RuntimeError("Expected a single index")
        info = table.index_stats(indexes[0].name)
        if info.num_indexed_rows != len(inputs.genre) or info.num_unindexed_rows:
            raise RuntimeError("Unindexed vectors")
        folder = Path("/tmp/test") / (mode.lower() + ".lance")
        sizes = {p.relative_to(folder): p.stat().st_size for p in folder.rglob("*") if p.is_file()}
        times[mode] = dict(
            load=writing,
            build=elapsed,
            table=sum(sizes.values()),
            index=sum(v for p, v in sizes.items() if "_indices" in p.parts),
            stats=str(info),
        )
        tables[mode] = table
        start = perf_counter()
    return db, times, tables


def main(repeat, pilot):
    inputs = Inputs(Path("/in"))
    pa.set_cpu_count(1)
    pa.set_io_thread_count(1)
    _db, meta, tables = index(inputs)
    proof = {}
    calls = {}

    def method(table, probes, refine):
        def get(j):
            return (
                prepare(table, inputs, j, probes, refine)
                .select(["row_num", "_distance"])
                .to_arrow()["row_num"]
                .to_pylist()
            )

        return get

    for name, mode, probes, refine in [
        ("lance_scan", "IVF_FLAT", 0, 0),
        ("lance_4", "IVF_FLAT", 4, 0),
        ("lance_16", "IVF_FLAT", 16, 0),
        ("lance_64", "IVF_FLAT", 64, 0),
        ("lance_sq", "IVF_SQ", 8, 3),
    ]:
        table = tables[mode]
        calls[name] = method(table, probes, refine)
        proof[name] = {}
        for j in inputs.jobs:
            if j["label"] not in proof[name]:
                plan = (
                    prepare(table, inputs, j, probes, refine)
                    .select(["row_num", "_distance"])
                    .explain_plan()
                )
                proof[name][j["label"]] = plan
    report = run(inputs, calls, repeat, short=pilot)
    summary = dict(meta=meta, version=lancedb.__version__, plans=proof, **report)
    print(json.dumps(summary, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main(int(sys.argv[1]), sys.argv[2] == "pilot")
