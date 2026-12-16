# How long does a checked v0.4 startup take?

A fresh Python process took a median **2.43 seconds** to read the release, open a local connection and verify the installed index, down from **3.57 seconds**. The improvement came from reconstructing the searchable text. The first six lexical searches took about 138 ms in either condition. A full client also pays for imports, encoder initialization and the MCP handshake. See the [client benchmark](performance.md) for that boundary.

## Where the time went

An initial single-core profile traced 206,752 individual regular expression searches to the 14 mechanics labels on 14,768 cache misses during index verification. A separate unprofiled pin took 2.12 s, including about 0.20 s inside six SQL `execute` calls. These timings motivated optimizing the Python matcher first.

The [matcher](../../src/funatlas/studio/mechanics.py) folds ASCII text to lowercase once. A union of the existing expressions finds the earliest possible match. A miss rules out all labels. On a hit each expression searches independently starting at that offset. For example, *first energy refund hand* can match the opening-hand phrase and two labels inside it. A scan that consumes the entire first match would lose the inner labels.

The published expressions use lowercase ASCII literals and no capturing groups. For other input alphabets the original Unicode case-insensitive search still handles boundaries, dotted I, long S and the Kelvin sign. The same 8,192-entry process cache serves indexing and later queries. The change preserves the vocabulary, index format, edition IDs and SQL checks. Each startup still validates the release and reconstructs all 15,506 projected documents.

## Measurements

Seven pairs of independent Python processes alternated order, starting with the reference. Each process used one logical CPU on Linux x86-64, Python 3.13.5, PostgreSQL 17.12 and the local vector edition `7190f74e1ec55d91512a2aac0be118fcc06e4b4bcb27f0b33c12431467e594fd`. A fresh process began with an empty Python cache. PostgreSQL and filesystem caches could remain warm. All searches used the lexical branch with the same PostgreSQL planner settings in both arms. No model was loaded.

| Median across seven launches per arm | Original matcher | ASCII fast path |
| --- | ---: | ---: |
| Load and validate the pack | 1,469.31 ms | 1,445.34 ms |
| Pin and verify the installed index | 2,100.94 ms | 969.64 ms |
| Python process CPU during pin | 1,929.48 ms | 802.97 ms |
| Load, connect and pin together | 3,566.20 ms | 2,429.40 ms |
| First six searches combined | 138.20 ms | 137.76 ms |
| Repeat the six searches | 122.86 ms | 128.09 ms |

The median wall time for pin dropped 53.85%. Each pair saved at least 1.11 s. The combined startup median dropped 31.88%. The repeat searches took 5.23 ms longer in the median, with overlapping ranges across launches. This small sample supports a startup improvement only. Each six-query batch returned the same 48 records in the same order. All processes ended with 497 cache hits and 14,849 misses.

The seven pin times in acquisition order within each arm were 2,084.27, 2,079.81, 2,107.22, 2,085.74, 2,100.94, 2,127.59 and 2,298.97 ms for the original matcher, and 969.91, 929.75, 970.87, 946.33, 969.64, 991.91 and 948.22 ms for the fast path. These are local development measurements. They give no concurrency or remote latency guarantee.

## Verify equivalence

The [regression tests](../../tests/studio/test_v4_startup.py) compare the previous expression-by-expression search with the optimized matcher. They check all ASCII boundary characters, overlapping phrases, punctuation, case, Unicode, long inputs, invalid input errors and every document's key, text and body digest in the three bundled editions. The comparison covered 863 v0.2 documents, 969 v0.3 documents and 15,506 v0.4 documents.

In a separate read-only PostgreSQL check, both matchers pinned all three installed vector editions. Altering only an in-memory revision, catalog title, source digest or note statement triggered the same exception type and message in each comparison. The [frozen index check](performance.md) also verified all 41 saved queries and the encoder sample.

```sh
uv run --offline --frozen pytest -q tests/studio/test_v4_startup.py
uv run --offline --frozen python -m scripts.studio.v4_index --verify docs/v04/index.json
```

## Repeat the timing

Run from a checkout with the dependencies installed and v0.4 active in the local `funatlas` database and schema. The example uses local peer authentication and a read-only connection. Choose an available CPU number and Unix socket directory for the host. The reference process swaps in the former matcher before loading the service. Timing starts after imports.

```sh
for arm in prior fast fast prior prior fast fast prior prior fast fast prior prior fast
do
  env -u FUNATLAS_UPDATE OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
    taskset -c 3 nice -n 10 .venv/bin/python -B - "$arm" <<'PY'
import json
import re
import sys
from functools import lru_cache
from hashlib import sha256
from time import perf_counter, process_time

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from funatlas.studio import mechanics


@lru_cache(maxsize=8192)
def reference(text):
    return frozenset(k for k, p in mechanics.FACETS.items() if re.search(p, text, re.I))


if sys.argv[1] == "prior":
    mechanics.facets = reference

from funatlas.studio import design_search, service

queries = (
    "opening hand energy refund",
    "customer waiting for ingredients",
    "re-roll a shop or skip a reward",
    "preview energy thresholds to avoid a commitment",
    "trigger order and adjacent grid positions",
    "replay variety after repetitive recipes",
)
dsn = "dbname=funatlas host=/run/postgresql port=5432 require_auth=none"
options = (
    "-c search_path=funatlas,public -c timezone=UTC -c default_transaction_read_only=on "
    "-c max_parallel_workers_per_gather=0 -c plan_cache_mode=force_custom_plan"
)
cfg = dict(autocommit=True, row_factory=dict_row, options=options, connect_timeout=2)


def measure(fn):
    start = perf_counter()
    value = fn()
    return value, round((perf_counter() - start) * 1000, 2)


started = perf_counter()
pack, load = measure(lambda: service.select_pack(expanded=True))
with ConnectionPool(dsn, min_size=1, max_size=1, open=False, kwargs=cfg, timeout=4) as pool:
    with pool.connection() as conn:
        assert conn.execute("SHOW transaction_read_only").fetchone()["transaction_read_only"] == "on"
        cpu = process_time()
        (edition, _), pin = measure(lambda: service.pin(conn, pack))
        cpu = round((process_time() - cpu) * 1000, 2)
        ready = round((perf_counter() - started) * 1000, 2)
    lib = service.Library(pack, edition, None, pool)

    def run():
        return [
            [r.model_dump(mode="json") for r in design_search.sources(lib, design_search.Search(query=q))]
            for q in queries
        ]

    rows, first = measure(run)
    same, repeated = measure(run)
    assert rows == same
    data = json.dumps(rows, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    print(sys.argv[1], edition, load, pin, cpu, ready, first, repeated, sha256(data.encode()).hexdigest())
PY
done
```

The final column in this run was `3a0ef59c70967c9b19d45c9a2adb5049c082df1d6bbac584b1547e18218c0f35`. Different data or search policies can change the digest.
