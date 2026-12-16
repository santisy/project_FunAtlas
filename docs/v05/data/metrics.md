# Steam review depth by game

The [frozen v0.4 parent](../../v04/release.md#choose-the-right-snapshot) includes both historical updates. Its 16,224 searchable records include 13,848 Steam review notes from 4,082 of the 7,300 games. The median game has one retained review. **338 games have at least ten review documents. Of those, 336 cover at least three topics.**

Use `by-game.tsv` to see which games gained evidence. Join `app` to the [title lookup](../../v04/reviews.csv). Use `depth.json` to compare the added material with the parent and the resulting edition. The report includes games with no reviews in every distribution.

## Reproduce the files offline

Run the [generator](../../../scripts/studio/field/edition_depth.py) from the repository root. Replace the example paths with one or more canonical `funatlas-review-backfill-1` files in parent-first order. The first file must extend the frozen parent. Each subsequent file must extend the previous one. The first command writes both outputs. The second compares both byte for byte without changing them.

```sh
.venv/bin/python -m scripts.studio.field.edition_depth --out reports --write first.json second.json
.venv/bin/python -m scripts.studio.field.edition_depth --out reports first.json second.json
```

The Python entry point `build(state, updates)` takes the checked state from [`parent()`](../../../research/evidence_loop/editions.py) and a list of `Path` objects. It returns the report dictionary and UTF-8 TSV bytes. An empty list gives a baseline comparison. The generator uses the [official decoder and update validator](../../../src/funatlas/studio/updates.py) in memory. It never selects an active edition or contacts Steam. The JSON records the cutoff, ordered update digests, parent and final revisions, and SHA-256 hashes of the input ledger and output TSV.

## Reading the counts

Each row starts with the AppID, discovery cohort (`genre`), sampling plan and four counts from the [public capture ledger](../passage-depth.tsv). The original [coverage study](../passage-depth.md) explains how the sets overlap.

| Column | Unit and scope |
| --- | --- |
| `captured_docs` | Distinct Steam review bodies in the game's capture |
| `unchanged_docs` | Captured bodies with equal creation and update timestamps |
| `usable_docs` | Unchanged bodies with an eligible passage in private search |
| `sampled_docs` | Bodies sampled in the original v0.4 study or either historical draw |

The remaining columns use `parent_` for frozen reviews, `added_` for admissions across the supplied chain and `edition_` for the combined set. The same names appear as sections in JSON, overall and within each `by_genre` cohort. `parent_searchable_records` and `searchable_records` cover all channels. All depth measures use only Steam reviews. Discussions, announcements, rules and store leads contribute nothing to review depth.

* **Documents.** `docs` counts distinct pairs of AppID and full review-body SHA-256. Two notes from the same document add one to depth. Identical bodies in two games contribute one to each game. `distinct_body_hashes` counts the text once across games in the group. The update validator rejects new bodies already present in the edition. `english_docs` and `schinese_docs` use the source language. `edited_docs` counts unequal timestamps. The parent includes 3,292 such documents and 10,556 unchanged ones. Historical supplements admit only unchanged reviews.
* **Topics.** `topics` counts distinct tags in the group. A note can appear in several `by_topic` entries. The parent has 13,928 tag assignments on 13,848 notes. In each game, `added_topics` counts tags in additions and `new_topics` counts only tags the game previously lacked. An added review about an existing topic increases depth without increasing topic breadth.
* **Detail.** `condition_and_response_notes` requires both structured fields on the same note. The parent has 591 such notes across 478 games. A `report` describes a feature or event, a `reaction` records an evaluation and an `attribution` conveys the reviewer's explanation. `plain_report_notes` is the subset of reports with an experience record and both optional fields empty. These fields measure annotation detail. Missing fields can reflect the extraction procedure, and an attribution alone cannot establish a causal effect.
* **Stance.** `unassessed_notes` counts an explicit unassessed stance about the feature. The 3,743 such parent notes are separate from 88 older notes with no structured experience (`no_experience_notes`). A Steam recommendation concerns the game as a whole. Neither missing nor withheld stance implies neutrality.

## Interpreting gains

The `depth` percentiles use linear interpolation across sorted document counts, with the minimum at 0% and the maximum at 100%. The game counts for 0, 1, 2, 3–4 and 5+ partition the cohort. The 10+ count is a subset of 5+. The three-topic threshold uses the union of topics across all reviews for the game.

`gain_by_starting_depth` groups games by their parent counts in disjoint bands from zero to ten or more. Each band includes games with zero gain in its median. The zero band shows how many games gained their first review. The report also counts first condition-and-response notes, new game–topic pairs and games newly reaching ten documents across three topics. A game may appear in multiple update windows. For the number of distinct games reached, use `added.depth.games_with_reviews`.

The generator checks parent document and edit counts against the ledger for every game, bounds combined counts by the capture, and reconciles added documents with admitted notes and the growth in searchable records. Public totals alone cannot establish whether an individual new body occurred in the private capture, was indexed, or had already been sampled. The historical sampled and usable sets overlap, so subtracting both from the capture would double-count some reviews. Selection budgets differ by cohort. These counts cannot estimate player prevalence, independent authors, or how often a design claim holds.
