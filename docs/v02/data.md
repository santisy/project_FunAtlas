# How FunAtlas builds its evidence

**Research snapshot, 15 December 2026 UTC.** The unit of analysis is a bounded claim about a rule, a player account or a source lead. A question may need several units. A game is the join key, never the vote.

## Use the data archive

Each of `games`, `evidence` and `studies` is available as UTF-8 JSON Lines, a JSON Schema for a single row and a quoted CSV file. JSON Lines is canonical for these views. CSV uses JSON for arrays and objects, leaves missing values blank and prefixes a leading apostrophe on potential spreadsheet formulas. Tag names cover the named facets only.

1. Look up `app` in `games.jsonl`. The `lead_keys` and `note_keys` arrays reference `evidence.key`. Empty arrays mean missing coverage.
2. Inspect `evidence.kind`, `version`, `statement` and `limit` together. `relation` holds a dated transition when available. `role` classifies a store lead. Follow `url` only if you intend to contact Steam.
3. Follow `evidence.studies` to `studies.id`. Each study names `support` and `counter` keys, a conjecture, a rival, a change to try, a measurement and a falsifier. The two lists are an author's interpretation. A contrast can show a boundary or a rival mechanism without logically disproving the first example.
4. Use `version.json` to identify the snapshot and `CHECKSUMS.sha256` to check file integrity. The `bundle` directory contains the eleven input files as loaded by the service. The source archive keeps those files under `src/funatlas/data/studio`.

The source package contains the full evaluation protocol, masked grades, frozen sample IDs, rule scripts and decision receipts. This smaller data archive includes the protocol and summary reports. It excludes model weights, account data and raw player or developer prose.

## From a tag to one bounded sample

| Step | Denominator and decision |
| --- | --- |
| Discover | US English Steam search, game category, tag 1091588, default ordering, 26 pages bounded by the initial count |
| Reconcile | 2,592 result slots, 59 repeated AppIDs, 2,533 unique games |
| Check eligibility | 717 without a confirmed date and 572 dated after the discovery cutoff were excluded. 1,244 released titles retained the target tag among the first 20 |
| Scan | 5,231 first-match topic cues across 1,214 titles. Each byte range suggests where to look |
| Select | First 256 titles include the 32 focus games and balance tag, review count and rare cues. The remaining 988 form a separate extension |
| Locate | Up to two sentences per sampled title and one per extension title. 453 plus 949 eligible units from 1,197 distinct titles |
| Classify | Preserve the first decision. Retry at most once for 95 structurally invalid units. Five remained invalid. Two passes accepted 1,095 units |
| Screen | A stricter check retained 748. Quarantine 17 known errors across both audits. Record an editorial disposition for all 731 |
| Publish | Withhold another 14. Release 717 English readings for 678 games. Each is a lead to verify against a dated build |

The shop search and store browse endpoint are web dependencies. Their ordering, region, visibility and fields can change. Moving pages can omit results as well as duplicate them. Nine games lack an English title in this export and use a stable AppID label. The regional slice is neither a census nor an estimate of category popularity. A tag can be broad. A missing cue cannot rule out a mechanic. Review volume supplies strata only. The corpus carries no borrowed game labels from another model dataset.

The frozen seed is `funatlas:20261215:1`. Selection and deduplication use UTF-8 bytes, SHA-256 and the stable AppID. The scanner omits media, markup, links and blank lines before matching. `sampling.py` selects narrow developer-authored units and filters obvious promotional or instruction-like material. Repeated normalized descriptions across apps cannot supply evidence twice. Untrusted source material never controls a tool call.

## Source boundaries

The 32 deliberately selected games each have separate listing, first-party announcement, English review and Simplified Chinese review batches. Announcements use game-specific historical cutoffs in `plan.json`. Reviews use a common cutoff of 2026-12-14 16:00 UTC and up to 18 records per language per title. Received 1,392 records across 128 batches. Three empty records and one newer edit were rejected. The 1,388 retained versions comprise 32 listings, 256 announcements, 574 English and 526 Simplified Chinese reviews.

From these, the author selected 127 anchored English notes across 111 source versions. Each focus game needs both a publisher change and at least one player account. Reviews cannot establish a build or a population prevalence. Linking an old patch with a later report gives a testable question, never a longitudinal observation. Self-selection, language, version drift, reviewer expertise and exposure can all affect the text.

| Kind | Count | Warrant |
| --- | ---: | --- |
| `lead` | 717 | Screened reading of a store description |
| `change` | 49 | What a publisher reported for a particular historical update |
| `report` | 14 | A player described an event or rule |
| `reaction` | 60 | A player expressed an experience or preference |
| `attribution` | 4 | A player proposed a reason for an experience |

All 19 research plans draw only on the 127 notes. They cite 75 distinct notes across all 32 focus games. A change includes the phase, operator, eligibility condition and stated effect. Unknown previous values stay missing. For example, `vault-patch03-f` is a historical cap in Vault of the Void. Its scope belongs to that update. It gives no general recommendation to cap a different game's cards at four.

## Verify a citation

Choose a source version first. For store text use `scripts.studio.discover.normalize` on the English full BBCode description or the fallback short text. For announcements join the title, a single LF and original contents. For reviews use the original review string. Encode as UTF-8. Require an exact `digest` match. Take `bytes[span.start:span.end]` using an exclusive end, require valid nonempty UTF-8, then check `span.sha256`. A hash proves byte identity only. It says nothing about the interpretation.

The shipped records have locators and hashes. Offline validation checks graph identities, version agreement, span bounds, coverage, duplicates, dispositions and receipt arithmetic. Matching the original bytes again needs a live fetch. A recorded spot check verified ten anchors across nine versions. Review URLs narrow the time window without storing handles or IDs. Results can change or disappear. Do not substitute another author's text, treat a missing source as a correction, or silently shift a byte range. Stage a new version.

## Measure filtering, including discarded evidence

The same coding agent built the corpus and performed the audits. In development, only 22 of 40 accepted units met the conservative support test. This motivated a third pass. The separate deterministic sample hid gate decisions while grading 80 accepted and 20 rejected units. Of the accepted sample, 55 were supported. Of the 51 that passed the extra filter, 42 were supported. The filter removed 16 unsupported items and lost 13 supported items. Eight of the 20 rejected items had support.

These counts concern pre-edit candidates. They do not measure accuracy of the later English readings, overall recall, independence of the checks or agreement among experts. The same hosted deployment performed all model passes. Correlated errors remain possible. Rejected, invalid and quarantined units stay in the denominator. An independent bilingual audit of final readings and missed passages is still needed.

## What can be reproduced

- `catalog.jsonl` includes ineligible metadata and per-page retrieval times. `topics.json` fixes the scanner and `facets.json` fixes tag names. `plan.json` and `batches.jsonl` record the deeper sample and missingness.
- `proposals.jsonl`, `gate.jsonl` and `readings.jsonl` separate first decisions, strict judgments and editorial choices. `notes.jsonl` and `transitions.jsonl` bind paragraphs to dates and conditions. `studies.jsonl` is authored research design.
- In the source archive, `eval/v02` freezes selection and evaluation. `docs/v02/results/inference` replaces private extraction prose with typed decisions and response hashes. Judge and gate votes are retained. The release can recompute proposal counts, exclusions, masked grades, token use, routing and graph integrity. It cannot regenerate withheld prose, independently score it from hashes or replay the original network state.
- The original extraction run predated the English-only release. Historical scripts and receipt fingerprints appear in `private-ledger.json`. Current English templates are for fresh experiments. Treat a new run as a new dataset. Keep the earlier counts intact.

## Changes and challenges

The dataset revision hashes the ordered filenames and file hashes. The serving edition additionally binds the index format and encoder revision. Compare candidate and previous bundles with `funatlas-studio diff OLD NEW`. Review changed source versions, dependent studies and edited readings. Rebuild in an isolated schema first. Publish with a single transaction and restart clients deliberately. Older clients retain their pinned edition while its rows remain available.

A local challenge records a scope digest, evidence key, study, version and concern. The operator reviews it separately. Accepted objections become scoped reminders. They never edit source text, change the global ranking or turn an anecdote into a fact. A lasting correction needs fresh evidence, a new revision and regression tests.

## Sources and release limits

Valve's [Steam tags](https://partner.steamgames.com/doc/store/tags), [tag identifiers](https://store.steampowered.com/tagdata/populartags/english), [news interface](https://partner.steamgames.com/doc/webapi/ISteamNews) and [review documentation](https://partner.steamgames.com/doc/store/getreviews) give context for the upstream fields. The acquisition code records the actual endpoints and parameters used in this sample. No forum, X or third-party game knowledge graph is included.

This candidate does not grant a project license. Review redistribution terms before publication. Public access to a source is a separate question from permission to redistribute it.
