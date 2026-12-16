# What the label check leaves out

A Steam review can support an English statement while two annotation passes
disagree about the topic. The field pipeline withholds the entire record at that
point. This study separates the quality of the statement from the quality of the
labels. It makes no changes to retrieval, admission or the published edition.

**Both blinded assistant readers judged 42 of 60 withheld statements and 44 of
60 published controls supported and useful.** The first reader's registered
result and the second reader's check are reported separately below. This is a
reason to review the statement and the disputed label separately. Fourteen of
the withheld statements missed the endpoint for both readers, so simply
restoring the whole pool would carry clear risks.

## How many records reach this point?

The [v0.4 ledger](../../eval/v04/field/decisions.tsv) records 17,195 review
candidates that passed extraction, alignment and entailment but stopped at
`unresolved-fields`. Those checks are fallible. An unresolved disposition also
covers missing or invalid annotations. The [refinement records](../../eval/v04/field/refinement.jsonl)
distinguish topic disagreements from the other reasons.

The [exclusion audit](seal.json) removes 53 published controls seen in
precision calibration, 100 in its test and one unresolved candidate whose
source recurred in the four-record maker diagnostic. The last match had a
different passage key. Neither historical packet list matched any additional
record. The study excludes entire previously sampled documents, including
packets that yielded no additions.

| Sampling plan | Games | Eligible unresolved | Of these, topic disagreements | Eligible published controls |
| --- | ---: | ---: | ---: | ---: |
| Original deckbuilders | 1,244 | 10,034 | 8,287 | 6,701 |
| Other genres, light | 5,656 | 4,969 | 3,990 | 4,503 |
| Other genres, depth | 400 | 2,191 | 1,779 | 1,666 |
| **Total** | **7,300** | **17,194** | **14,056** | **12,870** |

[Population by genre and sampling plan](population.tsv) reports all rejection
reasons after exclusions. The `unresolved` and `published` columns count the two
groups before exclusions. The eligible pool includes 17,192 distinct source
digest prefixes and 17,184 distinct passage digest prefixes across 4,217 games.
A single source can occur under more than one title.

## What could this change for a game?

The [coverage ceilings](depth.tsv) count distinct potential extra Steam review
documents within each app. In the edition with both historical updates, a
perfect recovery would have the following limits. Each row counts games.

| Games by present review count | Current games | Any unresolved candidate | Topic disagreement alone |
| --- | ---: | ---: | ---: |
| Zero, potentially gaining a first review | 3,218 | 1,454 | 1,243 |
| One, potentially gaining a second review | 1,992 | 1,211 | 1,063 |

In the light sample 1,314 games could gain a first review and 1,075 could gain
a second. Even accepting every eligible candidate could bring at most 160
additional light games to five review documents and none to ten. Every figure
is an upper bound before semantic, duplication and publication checks. A
threshold counts review documents only and says nothing about topic diversity.

The depth table also covers the original field edition and a separate edition
with the four maker diagnostic records. `newly_at_2_max` includes games starting
at zero with at least two candidates. `one_to_multiple_max` counts only games
starting at one. Rows with `all` aggregate narrower rows.

## The masked comparison

The [registered design](protocol.md) fixes the draw, matching and endpoint.
Ten unresolved candidates per genre were selected without reading their text
or ranking them by quality. The draw uses the original deckbuilder frame and
the light frame in the five other genres. Each has one published control. All
60 pairs share a genre, plan and source language. Of those, 23 share the game
and exact stratum, 15 share the game with another stratum, and 22 share the
stratum across games. The 82 games span 45 English and 15 Simplified Chinese
pairs. The statement in both arms is the original English proposal.

For each item the offline replay verifies the captured app, source digest,
UTF-8 boundaries, passage digest and receipt chain through refinement. It
checks that the published controls still have their original statement.
Only an opaque ID, the unmodified passage and the English statement enter the
private rating panel. Metadata and pairing stay in a separate file. Readers
can infer characteristics from wording. The design cannot establish population
accuracy or determine whether a disputed label was correct.

## How often did the statement stand on its own?

The primary reader assessed full support and concrete design usefulness
separately. A statement needed both to count. The second reader assessed the
same panel as a supplementary check. Neither reader saw the disposition or
the proposed tags in the panel.

| Reading | Withheld | Published controls |
| --- | ---: | ---: |
| Primary, supported and useful | 43/60 (71.7%) | 44/60 (73.3%) |
| Primary, support | 46/60 | 48/60 |
| Primary, useful | 56/60 | 56/60 |
| Second, supported and useful | 45/60 (75.0%) | 49/60 (81.7%) |
| Second, support | 46/60 | 51/60 |
| Second, useful | 58/60 | 57/60 |

The [primary results](results.json) include 33 pairs in which both statements
met the joint endpoint, 10 in which only the withheld statement did, 11 in
which only the published control did and six in which neither did.
The [second reading](reader-b-results.json) gave 37, eight, 12 and three,
respectively. In the 54 pairs selected through a topic disagreement, the
primary count was 37 versus 39 and the second was 39 versus 44. In the 38
same-game pairs the primary count was 26 on each side. See the
[primary breakdown](breakdown.tsv) and [second breakdown](reader-b-breakdown.tsv).

The two readers [agreed](agreement.json) on 111 of 120 joint outcomes
(92.5%, Cohen's kappa 0.799). Both counted 86 statements as supported and
useful and both marked 25 as misses. The primary reader alone counted one
additional statement and the second reader alone counted eight. Both counted
36 of the 54 topic-disputed statements and 39 of the corresponding controls.
This agreement can reflect shared errors. The study has no human reference
standard and measures judgments on isolated passages.

In a [post hoc check by game depth](depth-readings.tsv), both readers counted
13 of 18 withheld statements for games with no Steam review in the two-update
edition, 11 of 18 for games with one and 18 of 24 for games with two or more.
These are observed counts for the sampled games. No passage has been promoted.

### Precision limits

The primary proportions have descriptive 95% Wilson intervals of 59.2% to
81.5% for withheld statements and 61.0% to 82.9% for controls. The second
reader's intervals are 62.8% to 84.2% and 70.1% to 89.4%. A supplementary
normal interval using the sample standard error of the 60 within-pair
differences gives a primary gap of -1.7 percentage points (approximately
-16.8 to +13.4) and a second-reader gap of -6.7 points (-21.3 to +8.0).
These intervals illustrate sampling imprecision under a simple independent
pair model. They do not establish parity. The fixed genre quotas, distinct
app requirement and absence of the depth plan from the panel make
extrapolating to all unresolved claims unwarranted.

## Reproduction

Use the project Python environment from the repository root. Run
`python -B -m research.label_recovery.population` for the public ledgers,
sampling checks and coverage tables. Run
`python -B -m research.label_recovery.readers` to verify both readers'
summaries and agreement from public inputs. These steps use no private
review text.
Run `python -B -m pytest -q research/label_recovery` for synthetic boundary,
matching, masking and scoring tests.

Additional commands require private inputs from the original study.
`python -B -m research.label_recovery.panel` replays saved capture and
inference receipts offline. A missing or inconsistent receipt stops the run.
`python -B -m research.label_recovery.score` requires the sealed panel and
linkage plus a complete blind rating file. The required TSV columns are
`id`, `support` and `useful`, with binary ratings. Uncertainty receives zero.
The primary scorer ignores other columns and exports aggregates only.
`python -B -m research.label_recovery.readers --screen-private` verifies
the original ratings and reproduces [the primary](ratings.tsv) and
[second reader](reader-b.tsv) public files. These contain every binary
rating under an opaque ID. A conservative screen withheld a whole note on
possible name, identifier, quotation or three-word text overlap. It retained
78 primary notes and 97 second-reader notes. A blank note means the screen
withheld it. Existing outputs must match a repeat byte for byte.

For a controlled local check, `research.label_recovery.panel.retrieve(key)`
returns a verified eligible candidate. Keep its source passage and proposal
private. Nothing in these commands grants publication approval.
