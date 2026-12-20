# Did the v0.5 review notes help agents find player experiences?

16 December 2026 · Retrospective offline evaluation

We ran the same 30 requests against two editions. The v0.5 update added
2,517 notes drawn from Steam reviews. The table counts questions for which
two AI readers agreed that the same player account directly addressed the request.

| Where did the account appear? | v0.4 with both updates | v0.5 |
| --- | ---: | ---: |
| First ten search results | 4 of 30 | 3 of 30 |
| Checked list of up to 24 results | 5 of 30 | 4 of 30 |
| Sources selected by an agent that could not see the edition label | 4 of 30 | 3 of 30 |

Question `H07` accounted for the loss. This sample showed no gain and was too
small to establish a general decline.

This work used the existing catalogue, approved paraphrases, historical
model outputs and previously recorded stage counts. Isolated AI readers
also rated published statements and selected evidence or unmodified drafts.
No new player material was captured. No live Gemini or DeepSeek request,
embedding inference, production migration or evidence admission was required.
The experimental modules live outside the serving path.

## Read the evidence bundle

The following instructions refer to the full study archive. The source checkout contains the analysis programs and report template. To inspect the completed report, open `FunAtlas-Effect-Review.html` in a browser with JavaScript enabled
or read `FunAtlas-Effect-Review.pdf`. The page is self-contained. It
sends nothing and has no server dependency. It includes all 30 requests,
the exact candidate lists, selected paraphrases, individual ratings, original
synthetic game rules and 18 sets of proposed edits. The printable version
is in `print.html`. The earlier process and cost audit lives in `method-audit/`.

Start with H06, where a direct account was available but the maker chose
a disputed one. Then open H07, where the new list omitted a previously
useful account. Unrated evidence must remain unknown. A verified account
can establish a reported event for one player. It cannot establish a cause,
a population fraction or a better game.

## Recompute from the supplied files

Run the following in the extracted archive. The two verifiers use only the
Python standard library. The review used Python 3.13.5.

```sh
python -I -B verify.py
(cd method-audit && python -I -B verify.py)
sha256sum -c SHA256SUMS
```

The first command verifies stored digests, masked votes, exact statement
identity, release comparisons, maker assignments, previously confirmed
locations, exploratory ranking counts, screening losses and historical
answer and design scores. The second checks the earlier matched costs and
assessments. Hashes detect accidental drift. They do not authenticate the
archive author or establish the truth of a judgment.

The evidence is split across the following files.

- `cases.json` preserves each list as ordered references to the records
  displayed in that case. The reference binds the note key, title and
  statement. The same source can have different wording across editions.
- `results.json` holds the original comparisons. The initial consultation,
  checked list, standalone three-result test and historical windows have
  different scopes. Compare methods within the same scope.
- `supply.json` locates all 15 previously confirmed historical pairs.
  `cold-score.json` describes two later ranking experiments. These
  diagnostics were added after the primary results were known.
- `inputs/` contains the recorded plans, ordered lists, shuffled panels,
  aliases, ballots, prior ratings, anonymized approval fields and stage
  counts. The salts reproduce assignment order. Source review bodies,
  credentials, player identities, held paraphrases and reserved tasks are
  excluded. Reassessing the original passages requires the private archive.
- `source/` holds the isolated experiment, analysis plans and targeted
  tests. `test-run.log` records 166 passing tests across ten selected
  modules, including the two database tests. Live and encoder suites
  are outside this review. Both the tests and the clean replay in
  `replay.log` used disposable socket-only PostgreSQL instances.
- `browser-test.cjs` requires an existing Playwright installation and
  Chromium. It checks 30 questions across 180 list comparisons and 18
  design tasks at each of four viewport widths. The offline browser
  test fails on page errors or attempts to reach a network resource.
  The observed output is in `browser-test.log`.

## Replay against the published code

With the existing dependencies of FunAtlas, the pinned checkout and the
extracted bundle on disk, run from the root of the clean checkout. This
was verified against commit `73284341bc0ae2e0d1e79ad04654d4778cb6c7f6`
on Linux with PostgreSQL 17.12, pgvector, SQLite FTS5 and locale `C.UTF-8`.
Use a non-root account. Set `BUNDLE` to the absolute directory containing
the extracted `verify.py`. Use a Python environment containing the dependencies
of this checkout. No network access or remote database is required.

```sh
unset FUNATLAS_PROJECT FUNATLAS_UPDATE FUNATLAS_DB FUNATLAS_SCHEMA
unset DEEPSEEK_API_KEY GOOGLE_APPLICATION_CREDENTIALS
export PYTHONPATH="$PWD:$PWD/src:$BUNDLE/source"
python -B -m research.maker_workflows.effects.public_replay "$BUNDLE/inputs"
```

The replay opens a disposable local Unix socket and verifies that TCP
listening is off. It uses the recorded typed query plans and English
facets to rebuild 4,035 positions across four collections. It also
checks the exploratory ranking lists, prompt lengths and the release
locations of the historical positives. It does not regenerate or grade
answers. The original private import, audit and export modules depend on
local historical receipts. Those are unnecessary for these two public
verification paths.

## Interpretation and limitations

- Both releases contain 7,300 games. The earlier collection is v0.4 plus
  its two prior updates. The player-only search also excludes all 1,373
  new announcements. The two supplemental branches are separate research
  comparisons with 31 or 51 notes. The latter used the evaluation prompts
  themselves during discovery.
- Count a question only once. Direct credit requires two votes on the
  same statement for the same request. All first-reader positives were
  rechecked. Some historical non-positives have only one vote. Partial
  counts use the first reader. Maker confidence never determines credit.
- The 819 distinct public-edition question and note pairs include 548
  historical readings, 10 prior standalone ratings and 261 newly graded
  pairs of published statements. Across all four collections the export
  checks 915 question and exact-text pairs. The transfer panel included
  39 controls, preserving their earlier decisions.
- Of the 26 released lists without a confirmed account, H03, H07 and H22
  had eligible matches elsewhere in the published collection. H08, H18
  and H26 had confirmed matches only in earlier supplements. For 20
  requests the known ratings do not distinguish ingestion gaps from
  retrieval failures or genuinely missing reports. These counts provide a lower bound on available evidence.
- The interleaved and standalone alternatives recovered known direct
  examples on 4 and 3 requests, with 121 and 263 ungraded positions. The
  existing list had 4. Neither method demonstrated a gain. The repeat
  experiment kept 29 of 29 prior selections visible, up from 26. It can
  only help an exact repeat in the same project. No memory was written.
- Each of two isolated maker contexts saw 15 lists from each edition,
  one version per request. The design exercise instead gave each maker
  the same 18 tasks, with up to three drafts in different orders. Each
  endorsed the same nine passing drafts. The other nine remain failures.
  Ranking several proposals adds compute and changes the intervention.
  No design uplift from retrieval alone was established.
- The questions are public and their historical outcomes were available.
  All readers were AI systems with potentially correlated errors. Paired
  tests are descriptive and unadjusted for multiple comparisons. The
  historical archive used different search settings. Older samples
  sometimes excluded previously studied sources. Human enjoyment,
  current service latency and general performance remain unmeasured.
- The first preparation of a masked panel referenced a missing citation
  field. The correction reads the channel from the same edition. The
  earlier source is preserved as `inputs/panel-before-fix.txt` and the
  frozen ranking digest is in `panel-fix.json` in the source directory.
  The lists were unchanged. Method files and ballot hashes are checked
  before scoring.

## Decision on 16 December 2026

We kept bulk collection paused. We recommended a comparison on
independently authored requests unused for discovery, with the same
writer, instructions, cost accounting and evidence budget in both arms.
Track supported complete answers, unsupported claims, legal coverage and
displaced evidence on every request. A gain on familiar prompts or a
successful replay cannot authorize more collection. Resumption requires
a separate decision by the project owner.
