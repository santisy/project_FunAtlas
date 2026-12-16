# How fast can a maker get evidence?

Three operations have different costs. Installation validates the evidence, computes missing passages and writes a complete SQL projection. Starting a server pins and verifies that projection. A running client can then reuse its connections and encoder for many questions. Timings for a local search exclude hosted generation and any work done by the game maker.

## A slow first page after an upgrade

The first vector preview exposed a regression. After an upgrade, repeated calls to `browse_games` initially took about 1.4 seconds each. They later fell to about 0.12 seconds with no application change. PostgreSQL's background statistics update coincided with the transition. The same question was then tested under controlled conditions.

We copied the game and evidence tables with their indexes to session-local tables. One condition started with no statistics. In the upgrade condition we collected statistics for the old edition and then inserted the expanded edition. Each trial measured a first call, an identical warm call, a statistics refresh and another identical call. A rollback discarded each pair of tables. Background maintenance cannot analyze another session's temporary tables.

| Starting statistics | First query, median | Repeat, median | After ANALYZE, median | Join before and after |
| --- | ---: | ---: | ---: | --- |
| None | 204 ms | 184 ms | 185 ms | Hash to hash |
| Smaller edition | 2,559 ms | 2,342 ms | 182 ms | Nested loop to hash |

The [six trials](statistics-pilot.json) used PostgreSQL 17.12 and the private preview with 7,300 titles. All 18 responses had the same canonical digest. Updating statistics cost roughly 0.6 seconds per trial. A warm query alone left the poor plan intact. The installer now runs `ANALYZE` after writing a new edition. A read-only client needs no permission to change statistics. The experiment supports this choice on the observed upgrade path. Other query plans, deployments and workloads may behave differently.

Repeat with the earlier and expanded editions installed in one schema and permission to create temporary tables. The measurement copies whole tables and needs temporary disk space. Use a separate development database for comparisons.

After the timing trials the command checks the actual title browser against the in-memory evidence records. It queries each combination of source, topic and group, including cells with zero games. Every response must have the expected total and return a first title exactly when some game qualifies. The `topic_check` field records the edition, nonempty cell counts and a digest of the coverage table. This check runs outside the measured latency interval.

```sh
uv run --offline --frozen python -m scripts.studio.v4_statistics --out statistics.json
uv run --offline --frozen python -m scripts.studio.v4_statistics --verify statistics.json
```

## Why did a repeated search time out?

Switching among source filters reproduced a timeout on one PostgreSQL 17.12 connection. The [test](../../scripts/studio/v4_plans.py) cycles the query *card* across reviews, announcements, listings, public discussions and Wikipedia, with results balanced by discovery group. Every iteration uses the same backend. The driver preparation threshold was five and the per-statement timeout was five seconds. Elapsed time includes the rest of the search and cancellation.

| Planning policy | Completed calls | First failure | Time for failed call |
| --- | ---: | ---: | ---: |
| Automatic | 14 of 15 | 11th | 6,635 ms |
| Generic | 0 of 1 | First | 7,258 ms |
| Custom | 40 of 40 | None | — |

The [saved calls](plans.json) had matching rankings for each completed channel across policies. The median elapsed time under custom planning was 158 ms and the maximum was 362 ms. The [read transaction](../../src/funatlas/studio/service.py) now sets `plan_cache_mode` to `force_custom_plan` locally so the planner sees the actual filter values. This costs planning time on each call. The short, ordered test estimates neither a general failure rate nor an advantage on other databases.

```sh
uv run --offline --frozen python -m scripts.studio.v4_plans --verify docs/v04/plans.json
```

## What does an approximate index miss?

An agent may ask for evidence about a single game. A fast search across the whole catalog can then leave few matches after the title filter. The [index benchmark](../../scripts/studio/v4_index.py) measures how closely each query reproduces a full distance ranking for the requested population. It uses the same 41 [development questions](../../eval/v02/evidence.tsv) with and without a restriction to the target title. This measures agreement with the exact vector search. A designated record can still be irrelevant or far down the exact list. The [dialogue study](engine.md) measures whether the agent retrieves the intended evidence.

The reference query orders by cosine distance and breaks ties by record key. For each question we save up to 40 neighbors. A short reference list supplies its own denominator, so finding none of a title's three records scores zero. We compare the top five and top 40 separately. Each question has equal weight. A query with fewer results than its reference counts as underfilled. An empty query counts in both columns.

The approximate runs build one HNSW graph on a temporary copy, remove the title index and check the plan before timing. This isolates the cost of applying a filter during approximate search. The planner could instead use the title index when available. One warm-up precedes three timed passes in alternating order. Each query must return the same ordered keys in all four passes for the same index. Rebuilding a graph can change those keys. The SQL timer starts after embedding the question and ends after fetching the results. The p95 uses inclusive interpolation over the timed calls.

The [saved measurements](index.json) include ordered evidence keys and the three durations in nanoseconds for each query. Offline verification checks their scope, recomputes the overlaps, checks the reference sizes and reconstructs the latency summaries. It also checks the identity of the separate encoder sample. It cannot recover an unseen vector distance or authenticate a clock reading.

```sh
# Read the stored data without PostgreSQL or an encoder download.
uv run --offline --frozen python -m scripts.studio.v4_index --verify docs/v04/index.json
# Repeat using an installed vector edition and temporary database objects.
uv run --offline --frozen python -m scripts.studio.v4_index --out index.json
```

## Measure the real client

The [stdio benchmark](../../scripts/studio/v4_latency.py) starts three separate processes per edition. The order is v0.3, v0.4, v0.4, v0.3, v0.3, v0.4. Each process gets the same 41 [development prompts](../../eval/v02/evidence.tsv) for semantic search, the same 41 evidence keys for inspection and 41 consecutive six-game pages. The expanded index also serves 11 each of player comparisons and dated change lookups. A timer surrounds the complete tool call. The startup measure includes the handshake. The inventory measure includes startup and tool discovery.

The client records empty results and response sizes. It compares canonical digests for all returned values across process restarts within each edition. The check fails on an unexpected version, a missing inspection or an inconsistent response. The percentile is the nearest rank. Three startup measurements distinguish gross differences only. This sequential workload says little about concurrent traffic.

```sh
# Both vector editions must already be installed.
uv run --offline --frozen python -m scripts.studio.v4_latency --out timing.json
uv run --offline --frozen python -m scripts.studio.v4_latency --verify timing.json
```

Verification recomputes the summary and checks the edition and query fingerprints. It cannot authenticate a wall-clock measurement. The benchmark excludes API credentials, project feedback and optional game access. The [usage meter](costs.md) and [dialogue study](engine.md) address hosted work separately.

### Recorded results

The [final client run](latency.json) served 804 calls after discovery. All expected records were present. These figures describe a single local client and the original v0.4 study edition. The 737 supplementary records use a separate index.

| Operation | v0.3 median | v0.4 median | v0.4 p95 | Calls in v0.4 |
| --- | ---: | ---: | ---: | ---: |
| Startup with handshake | 4,502 ms | 6,764 ms | 7,340 ms | 3 |
| Startup through inventory | 4,516 ms | 6,795 ms | 7,360 ms | 3 |
| Semantic search | 30.4 ms | 103.1 ms | 291.0 ms | 123 |
| Inspect evidence | 5.9 ms | 5.8 ms | 9.3 ms | 123 |
| Browse titles | 23.0 ms | 127.7 ms | 160.6 ms | 123 |
| Compare reactions | — | 14.6 ms | 77.6 ms | 33 |
| Inspect a change | — | 7.5 ms | 61.6 ms | 33 |

The larger collection has a visible startup cost. Keep the MCP session open while the maker works. In an [earlier run](latency-initial.json) the expanded startup median was 7,637 ms, while median search took 94.7 ms. Differences between these two short runs include host load. The [paired startup experiment](startup.md) separately measures one implementation change.
