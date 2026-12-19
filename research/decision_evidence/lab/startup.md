# Faster repeated local lookup

The optional `--prepared` profile moves the repeated construction of the lexical corpus to a one-time local step. Use it if a maker starts fresh sessions frequently. Keep the normal command for one-off work or if the files cannot be verified. The option makes no change to the selected material, BM25 expression, scoring, role filters, link review or citation receipts. [Comparison plan](startup-plan.md) · [All paired times](../evidence/lookup-time.json) · [Source and ranking checks](../evidence/lookup-parity.json)

## Try it

From a trusted checkout or the extracted packet, install the locked environment as in the [local guide](README.md). Run the following from the same package root each time.

```sh
python -m research.decision_evidence.lab.prepared
python -m research.decision_evidence.lab.prepared --verify
python -m research.decision_evidence.lab --prepared --query "Can a worker take away the choice of what to plant?"
python -m research.decision_evidence.lab --prepared --linked --app 2666510
```

For an MCP client use `python -m research.decision_evidence.lab --prepared --linked --series` with the same working directory. The server reads standard input. The flag is optional. The regular path rebuilds the edition and screen on every new process. Both paths load the library lazily and create a new in-memory FTS5 index for that process. The prepared profile cannot be used with the optional hybrid route or paid selector.

## What is stored

The [preparation code](prepared.py) reconstructs the edition through the regular snapshot validator. It materializes a private, 20,691,594-byte JSON file under `.cache/work/decision_evidence/lexical/`. It never overwrites an existing file. It publishes a complete file with a hard link inside the same directory on a local file system. Use an ordinary checkout and a private writable cache. The path is fixed by the pinned content digest. No user-supplied path, pickle or external database is used. Keep this file out of source control and distributions.

To preserve BM25 statistics, all 19,397 released non-store statements still contribute to the index. These include **473 statements excluded from delivery**. The file includes the released index text for them and omits their source cards. Do not share this cache as a new dataset. The prepared material contains no search logs, challenge history, private briefs, observations, model answers, held-out task labels or raw review archive. Each caller must still open citations, and exclusions are applied at request time.

The reader checks file kind, path, size and SHA-256 before parsing the same bounded bytes. The projection pins the edition, the studio, depth, field and v0.5 release data, review dispositions, context, archive checks and selected screening and projection code. The loader recomputes the input digest on first use and compares the set of available keys to the archive audit and screen. Missing or changed files stop the prepared lookup. Use the ordinary route on a verified checkout if in doubt. An existing session holds the version it opened. Restart after a release or screen change. A developer changing the release or guards needs to rebuild the projection, review changed outputs, record a fresh pin and repeat parity checks.

These checks rely on the trusted local program and its pins. They do not protect against someone who can replace the verifier, prove that the original reviews are true, or turn a scope label into a fact about a new project. The published packet contains the program, hashes and results. It excludes the local projection.

## Are the outputs equal?

The [comparison](compare_prepared.py) reproduces the two connection and evidence scripts, including their deliberate refusals, against the previous baseline transcripts. It also compares both libraries directly in one process.

| Check | Result |
|---|---|
| All short cards and full responses, including receipts | 18,924 equal |
| Rejected even if a caller supplies the entire key set as available | 473 in both |
| Filtered searches | 265 equal, 1,841 result slots, eight empty |
| Withdrawals and context-only requests within the search check | 48 and 24 |
| Connections reached by paging through the six genre filters | 140 across 22 pages |
| Basic and linked stdio exchanges | 21 and 20 equal, including eight and four deliberate rejections |

The search checks draw 80 short query fragments from each role, vary title, genre, role and limit, add the 24 context requests and a nonsense search, and sometimes remove the source that supplied the fragment. This deliberately probes consistency. It is unsuitable for scoring relevance. The [error cases](test_prepared.py) also cover an altered byte, links, a named pipe, an oversized file, changed inputs, a forced stale citation and one client's exclusion not affecting another.

## How long does a new session take?

After preparation, the median time to list the 15 tools and get a first answer to a lexical search in a new process fell from **10.76 to 4.98 seconds**. Comparing these two medians gives a 53.7% reduction. All five pairs were faster. Under the planned criterion we first subtract the times within each pair, then take the median saving. That gives 6.51 seconds, or 60.5% of the standard median. The one-time build took 10.41 seconds, recovering its cost after about two new sessions at this rate. A running process already reuses its library.

| Pair | Started first | Full, s | Prepared, s | Saved, s |
|---:|---|---:|---:|---:|
| 1 | Full | 9.490 | 2.980 | 6.510 |
| 2 | Prepared | 8.821 | 2.917 | 5.904 |
| 3 | Full | 10.758 | 8.707 | 2.051 |
| 4 | Prepared | 22.577 | 7.490 | 15.087 |
| 5 | Full | 28.558 | 4.983 | 23.575 |

Times varied substantially, including during tool listing, which does not read the index. Prepared launches ranged from 2.92 to 8.71 seconds. No outlier was removed. Treat these figures as local evidence about the cost of rebuilding a frozen library, with considerable uncertainty about the size of the gain elsewhere.

| Median wall time | Full | Prepared |
|---|---:|---:|
| Open client and list tools | 2.353 s | 3.245 s |
| First lookup | 8.405 s | 1.738 s |
| Subsequent lookup | 0.0506 s | 0.0424 s |

The [measurement](startup.py) ran one stdio process at a time from a clean extracted copy on this Linux host, with a fresh home, no provider credentials and an explicitly fixed module path. All ten servers read the same [questions](startup_receipt.py) and produced identical structured responses to each one. Each received a first question, four further questions and a repeat of the first. Tool listing includes opening the client and launching the server. The reported total sums listing and the first call within each process. Medians of the two parts need not add to the median of the total. The later median pools 25 calls per method. Page cache, bytecode, system load and variation in the SDK can affect these results. This small host comparison does not predict other machines, hosted models, a running server, browser latency, or the quality of a proposal.

**Earlier development series.** The [first five pairs](../evidence/lookup-development.json) gave 9.43 and 2.97 seconds, with a 10.91 second build. Input binding mistakenly included six unrelated development files outside the four directories used by this edition. A clean checkout would have rejected that file. We restricted the binding to the four edition directories and the listed review and code inputs. We kept the original results, then reran every pair and parity check in an extracted package. The response hashes agree across both runs. No timing from the first run enters the table above.

## Repeat the checks

Use the locked environment. The first command requires the preparation step above. The second writes a fresh copy under a disposable directory and prints new timing JSON to standard output. It runs without references to the recorded elapsed times, and does not overwrite them.

```sh
python -m research.decision_evidence.lab.compare_prepared
python -m research.decision_evidence.lab.startup
python -m pytest -q research/decision_evidence/lab/test_prepared.py
```

The [portable replay](../replay.py) checks the arithmetic, agreement of response hashes across timing trials, and the archived transcript digests. To revalidate every card and search against the local snapshot, run the comparison command. The recorded times have no independent attestation.
