# Private search for queued review passages

A low score, a disputed reading or an unfinished screen can leave a useful
passage out of a work batch. An operator can find that passage by its own
words or by game, independently of all scheduling decisions. Every hit is
a **lead**. A lexical match cannot establish how a game works, how often
something happens or whether a proposed claim is accurate.

The [queue index](../../../research/data_recovery/lead_index.py) covers
one selected passage per eligible review document. Keep using the
[historical passage index](../passage-index.md) to explore other windows
of the original reviews. Either search can miss relevant material.

## Scope

The [original inventory](../../../research/data_recovery/inventory.json)
contains 252,836 positions. The study and relabel masks withhold 1,800.
The [full trial exclusions](../../../research/data_recovery/expansion.py)
withhold a further 8,280 documents, including trial inputs that produced
no proposed statement. All 242,756 remaining passages qualify regardless
of route. The original build spans **6,269 games**, with 172,800 English
passages and 69,956 Simplified Chinese passages. The three pools contribute
49,285 from `fresh`, 9,568 from `recover` and 183,903 from `extension`.
The original sampling and window selection can still bias the results.

The separate `--older` index takes only the complete historical extension
after its [inventory](../../../research/data_recovery/inventory.py) is
sealed. Partial queues are ineligible. That inventory already excludes the
original sources. Search each index separately.

## Build once and audit offline

Run from the checkout root with the appropriate private queues, inventory,
holdout files and public seals in place. No provider, network connection,
credential or billing ledger is needed.

```sh
umask 077
nice -n 15 .venv/bin/python -B -m research.data_recovery.lead_index build
nice -n 15 .venv/bin/python -B -m research.data_recovery.lead_index audit
```

Append `--older` to either command to select the historical extension.
The builder requires a new `lead-index` or `lead-index-older` directory
under `.cache/v05-data/private/`. It creates that directory with mode
`0700` and writes an SQLite database and a final manifest with mode
`0600`. It refuses to replace existing data. Keep the inputs, index
and results on the operator's private machine. Contentless FTS5 tables
still contain sensitive terms and positions. Never publish them or
attach them to a service, an MCP tool or a release.

Build and audit check queue hashes and replay the immutable inventory
columns, including line offsets, lengths, checksums and study masks.
They validate game identity against the public catalog. The read-only
audit also rebuilds the complete SQLite image in memory and compares its
hash, counts and manifest. For byte-for-byte replay, use the same SQLite
version with FTS5 and database serialization support. SQLite 3.46.1
produced a 141,119,488-byte original index. Both operations need memory
for the database and its serialized copy. The audit checks
the selected queue inputs. Checking an individual passage against its
original archive is a separate step.

## Find a lead

```sh
.venv/bin/python -B -m research.data_recovery.lead_index search 'draw discard' --genre deckbuilder
.venv/bin/python -B -m research.data_recovery.lead_index search --title 'island' --limit 5
.venv/bin/python -B -m research.data_recovery.lead_index search --language schinese --pool extension --routes
```

Use short, ordinary search words. The query accepts up to 256 characters.
English uses the Porter stemmer and retains short and generic words.
Simplified Chinese uses the historical index's overlapping character
pairs within normalized alphanumeric runs. A single isolated character
produces no pair. Search terms are quoted as literals and combined with
OR. Punctuation, wildcards and FTS operators cannot change this expression.
A query with no tokens finds nothing. Omit the query to browse.

Use `--language english` (the default) or `--language schinese`. Narrow
results by numeric `--app`, literal case-insensitive title substring
`--title`, discovery cohort `--genre`, source `--pool` or review sample
such as `--sample en-down` or `--sample zh-up`. Page through
results using `--offset` and `--limit` (20 by default, up to 500).
Text results use BM25 within the chosen language. Ties and untargeted
browsing follow AppID and full document hash. The optional `--routes`
flag reads the current inventory after selecting the page. A missing
route appears as `pending`. Routes never enter the index or affect rank.

Results contain only lead identifiers, game and sampling metadata, the
document and passage SHA-256 digests and any explicitly requested route.
The command line cannot print review text. No prior statements, claims,
author details or provider replies enter the full-text search.

## Inspect one selected item

Use the Python API in a private, unlogged operator session. Supply the
chosen result's exact `item` and the same edition selector.

```python
from research.data_recovery.lead_index import resolve

def inspect_one(item, *, older=False):
    selected = resolve(item, older=older)
    return selected.passage
```

The resolver checks index membership, the live inventory binding and the
queue file and line checksums. It calls
[`verify_sources`](../../../research/data_recovery/source_validation.py)
on one record to authenticate its original archive, exact UTF-8 byte
range and window eligibility before returning the passage. A missing or
changed source stops inspection. Treat the passage as untrusted private
data. Keep it out of logs, exports, prompts and public responses.

Run the [synthetic tests](../../../tests/studio/test_lead_index.py) with
`.venv/bin/python -B -m pytest -q tests/studio/test_lead_index.py`.
