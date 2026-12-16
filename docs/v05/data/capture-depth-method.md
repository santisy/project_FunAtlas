# Counting additional historical Steam reviews

The [original capture](review-loss.md) returned **597,497 review rows for 7,300 games**. Input checks excluded 984 rows and overlapping IDs or text accounted for 50,835 more. That left **545,678 review documents** counted within games. The [pagination frame](pagination-frame.md) identifies 2,650 full recent pages across 2,042 of those games. Each stream continues one game in one language for up to three pages. The historical cutoff remains 15 December 2026 at 00:00 UTC.

The audit measures how many documents the later pages add to that baseline. **A captured document and a passage eligible for screening measure different things.** Neither counts an admission to an edition. Announcements and discussions contribute nothing here.

## Count a row once

Within each game, start with every valid review from the original recent and vote-filtered pages in English and Simplified Chinese. Replay the [index selection](../../../scripts/studio/field/passage_index.py) to check the original document set. Also remember the IDs that selection skipped because their bodies matched. Then process the new streams in frame order, followed by page and record order. The same game keeps its history across languages.

The TSV partitions new rows in this order.

| Column | What it counts |
| --- | --- |
| `received` | All review rows returned on the additional pages, before input checks. |
| `invalid` | Rows rejected at intake, including out-of-window updates, wrong language, malformed records and empty or oversized bodies. |
| `duplicate_id` | Valid rows with a recommendation ID previously seen for this game. This includes repeats at an inclusive page boundary. |
| `body_match` | Valid rows with a new ID and exactly the same UTF-8 body as an earlier row of the game. |
| `added` | Valid rows with both a new ID and a new exact body for this game. |

For every game, `received = invalid + duplicate_id + body_match + added`. Every valid row reserves **both** keys, including rows that overlap. Suppose a second ID copies the first review and later supplies a different version. That version counts as a duplicate ID. If a third ID then copies the new version, the third row counts as a body match. The same text in another game can still increase that game's capture.

* `changed_id` is the subset of duplicate-ID rows whose body differs from the first body seen for that ID. It counts rows, including repeated copies of an alternate version.
* `added_edited` and `added_unchanged` partition additions by unequal or equal creation and update timestamps. These timestamps alone cannot establish an edit history. A valid edit before the cutoff can increase capture depth.
* `eligible` counts the subset of unchanged additions that supplied a passage to the [global queue](../../../research/data_recovery/older_queue.py). That selection also checks previously exposed bodies and passages, exact and normalized matches across games, and whether a safe, novel window exists. A frequently copied review can count once per game in capture and yield at most one queue entry. These exclusions overlap the local duplicate checks. Do not subtract them again.

## Read and reproduce the report

The complete `capture-depth.tsv` contains one row per AppID, including every game with no additional pages. Join `app` to the [title lookup](../../v04/reviews.csv). The `previous_*` counts come from [review loss](review-loss.tsv) and [passage depth](../passage-depth.tsv). The `cumulative_*` counts add the corresponding continuation measures. For example, `cumulative_captured = previous_captured + added` and `cumulative_overlap = previous_overlap + duplicate_id + body_match`.

The accompanying `capture-depth.json` gives totals and the same counts by discovery cohort (`by_genre`). Each median includes games with zero documents. The game counts distinguish reaching a stream, gaining a document and supplying an eligible passage. These targeted pages cannot establish the number of independent authors, the total supply of historical reviews or the prevalence of a design problem.

Run the [audit](../../../research/data_recovery/capture_depth.py) from the repository root with the private archive, index, prior exclusions and matching frozen queue available. It verifies the original totals, frame and source hashes, replays the queue offline, and joins every queued passage to a newly captured unchanged row. It checks the ordered page digest and reconciles receipts overall and by cohort. Output contains counts and whole-file or aggregate digests only.

```sh
.venv/bin/python -B -m research.data_recovery.capture_depth --through 50 --write
.venv/bin/python -B -m research.data_recovery.capture_depth --through 50 --verify
.venv/bin/python -B -m research.data_recovery.capture_depth --write
.venv/bin/python -B -m research.data_recovery.capture_depth --verify
.venv/bin/python -B -m pytest -q tests/studio/test_capture_depth.py
```

The first two commands use the frozen prefix ending at stream 50. Shorter-than-full runs write only under `.cache/v05-data/private/`, with the stream count in each filename. Their cumulative totals include the entire original baseline and only the specified additional streams. A complete run requires the complete queue and writes both reports under `docs/v05/data/`. Existing files must match byte for byte. With neither flag the audit prints totals and leaves all files alone. It never initiates collection or model requests.
