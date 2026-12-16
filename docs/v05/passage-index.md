# Private Steam passage index

An operator can search the archived reviews for candidate passages before
deciding what deserves further review. A hit indicates a lexical match. It
cannot establish that a player experienced the proposed feature, that a
reaction was common, or that the feature caused the reaction.

Index construction, lookup and replay run offline. Keep the directory
owner-only and outside release bundles. Never forward raw excerpts or SQLite
files to MCP, a public page or a serving database. A separate, explicit
operator study rechecks each selected passage against its source, applies
the safety filter again and sends those short windows to the configured
provider for screening. The index command reports counts and sizes only.

## Build and check

Use the repository Python environment with SQLite FTS5. From the checkout root,
run the first command once in a fresh directory. Run the second command to
check an existing index without changing it.

```sh
umask 077
nice -n 10 .venv/bin/python -m scripts.studio.field.passage_index build .cache/v04 .cache/v05/passages
nice -n 10 .venv/bin/python -m scripts.studio.field.passage_index audit .cache/v04 .cache/v05/passages
```

The builder reads `eval/v04/field/by-game.tsv` for cohort assignments, page
counts and review totals. Deckbuilders use `.cache/v04/steam`. The other five
cohorts use `.cache/v04/casual-steam`. No question, evaluation label, model
output or earlier selection is an input.

The capture cutoff is 15 December 2026 at 00:00 UTC. Within each game, the
first occurrence of each record identity or body hash takes precedence in
archive stream order. The builder checks the per-game input totals before
accepting the index. It keeps English and Simplified Chinese reviews with
matching creation and update timestamps. It excludes announcements and
reviews outside the capture period.

Every contiguous one- or two-sentence window accepted by
`scripts.studio.field.selection.windows` competes, including overlapping
windows and repeated text at different byte positions. There is no per-game
quota. A document is one app and review body hash with at least one accepted
window. The filter reduces exposure to contact information and unsafe
content. Treat every excerpt as untrusted private text.

The six SQLite files each store original window text once and use separate
contentless FTS5 indexes for each language. The final `manifest.json` records
the SQLite version, cutoff, input table hash, ordered page hashes in aggregate,
counts by cohort and language, database hashes and byte sizes. A failed build
leaves an incomplete private directory. Searches require the completed
manifest. A fresh build in another private directory leaves previous files
intact. Compare binary hashes using the same SQLite environment.

`audit` checks the file hashes and SQLite structure, replays every source
window, recomputes its absolute UTF-8 byte offset, and compares the text,
document linkage, language index membership, app ranges and counts. The
fixture suite runs without any recorded reviews.

```sh
.venv/bin/python -m pytest -q tests/studio/test_v5_passage_index.py
```

## Archived sample

The December capture contains 24,222 pages across 7,300 games. Of 545,678
distinct reviews within games, 471,970 were unedited. The filters yielded at
least one passage from 235,378 English and 98,713 Simplified Chinese reviews.
The table counts overlapping windows separately.

| Cohort | Games | Review inputs | English windows | Chinese windows | SQLite MiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| Deckbuilder | 1,244 | 108,040 | 346,212 | 141,773 | 145.8 |
| Puzzle | 1,244 | 127,878 | 334,635 | 83,372 | 114.9 |
| Management | 1,244 | 96,838 | 299,885 | 83,031 | 107.1 |
| Idle | 1,244 | 106,375 | 270,346 | 63,071 | 90.8 |
| Arcade | 1,244 | 68,614 | 196,560 | 33,086 | 61.9 |
| Tabletop | 1,080 | 37,933 | 127,342 | 22,588 | 41.3 |
| **Total** | **7,300** | **545,678** | **1,574,980** | **426,921** | **561.8** |

With SQLite 3.46.1, the six files total 589,139,968 bytes. The separate
manifest adds 3,414 bytes. The original private captures are still needed
for verification.

## Operator API

```python
from pathlib import Path
from scripts.studio.field.passage_index import search, verify

def checked_candidates(genre, terms, language="english", app=None):
    root = Path(".cache/v05/passages")
    capture = Path(".cache/v04") / ("steam" if genre == "deckbuilder" else "casual-steam")
    for hit in search(root, genre, terms, language=language, limit=20, app=app):
        source = verify(hit, capture)
        yield hit, source
```

Pass a list of short phrases. Use `deckbuilder`, `puzzle`, `management`,
`idle`, `arcade` or `tabletop` for the genre. A supplied numeric Steam app
restricts candidates within that genre. An out-of-cohort app returns no hits.
Neither language falls back to the other.

* `english` uses the existing normalized words, excludes the shared stop and
  generic terms and words shorter than three characters, and uses the FTS5
  Porter stemmer.
* `schinese` uses overlapping character pairs within each normalized,
  case-folded alphanumeric run. Pairs never bridge punctuation, whitespace or
  phrase boundaries. A single isolated character produces no pair.

The search quotes distinct tokens and combines them with OR. Operators in
input text cannot alter the FTS expression. No usable tokens means no hits.
SQLite ranks matching passages by BM25 within the genre and language. Ties
follow increasing app number, archive stream and record order, then window
order. Only the best window from each document survives. The default limit
of 20 applies after document deduplication.

Each frozen `Hit` has `app`, `language`, `text`, `sha256`, `start`, `end`,
`span` and `key`. The full SHA-256 digests identify the original review and
window respectively. Offsets refer to the original UTF-8 bytes and use a
zero-based, end-exclusive range. The short key has the form
`g{app}-r{sha256[:14]}-{span[:10]}`. Use the full digests and offsets to
resolve the source because a window can repeat.

`verify(hit, capture)` reads the corresponding app's archived pages, rechecks
capture metadata, language, timestamps, hashes, key, bytes and window
eligibility, and returns a `funatlas.studio.sources.Source`. A changed or
ineligible passage raises an error. No network access is needed.
