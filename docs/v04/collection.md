# Building the evidence collection

The public release lets a reader inspect a decision, repeat the analysis, construct the database and use the tools. A private rebuild also resolves the original source bytes and replays provider responses. A fresh collection answers a third question about what the sources contain today. These exercises can produce different results.

## Start with one record

A [Catan Universe account](../../eval/v04/field/precision-calibration.tsv) reports a problem during a timed turn. Its key is `g544730-r0abaf730568148-8f4bb32d19`. The full review recommends the game. We kept the narrower criticism about a blocked roll and a running timer. The only claim licensed by that row is what the player reported. Testing the timer requires a game build.

In this snapshot, seven requests for the game's Steam sample returned 638 items. Across pages 101 were repeated, 26 announcements fell outside scope and 107 items had no eligible window. The 404 other items gave us a pool of excerpts. We selected 44, made six initial extraction batches and obtained 26 proposals. The [decision ledger](../../eval/v04/field/decisions.tsv) accounts for all 44 candidates, including the ones with no proposal. A forum sample, when present, has its own ledger entries.

From a checkout, trace this example and one rejected extraction through the checked ledgers using Python 3.12 or 3.13.

```sh
python -I scripts/studio/field/lineage.py g544730-r0abaf730568148-8f4bb32d19
python -I scripts/studio/field/lineage.py g3084370-r646a8e507a7dfc-8f15c5fa03
```

The second case confused a predicted bounce with an actual collision. Its source review blocked publication despite two admission passes. Use `--json` to inspect the exact input and response digests and any retained observation. Each batch may cover multiple candidates. See the [cost notes](costs.md) before aggregating usage.

To verify the sampling counts above, run the following at the repository root.

```sh
python - <<'PY'
import csv, json
from collections import Counter
from pathlib import Path

root = Path("eval/v04/field")
with (root / "sampling.jsonl").open() as file:
    row = next(x for x in map(json.loads, file)
               if x["app"] == 544730 and x["stage"] == "casual")
print(row["counts"], len(row["channels"]), len(row["batches"]))
with (root / "decisions.tsv").open() as file:
    reasons = Counter(x["outcome"] for x in csv.DictReader(file, delimiter="\t")
                      if x["app"] == "544730" and x["stage"] == "casual")
assert reasons.total() == row["candidates"]
print(reasons)
PY
```

The public [dataset guide](data.md) describes the extracted data archive and its tables. From a checkout, run `uv sync --frozen`, then `make studio-data` to create the data archive, `make studio-explorer` to build the standalone browser or `make studio-field` to verify the receipts, studies and analytical summaries. These commands need no model key, Steam requests or PostgreSQL server once dependencies are installed.

For an individual new check, the following command contacts Steam and reports whether both document and span digests still resolve. Fresh responses can miss edits, deletions or items no longer returned by the query. An optional `--show` displays the verified excerpt on the local terminal. Avoid recording it in public logs.

```sh
uv run --frozen python -m scripts.studio.field.source_check \
  --key g544730-r0abaf730568148-8f4bb32d19 --live
```

Use `--local path/to/source` in place of `--live` for a complete normalized local document. Discussions support only this mode. The [public recheck](../../eval/v04/field/source-check.json) uses a fixed salt, three English reviews, three Simplified Chinese reviews, two changes and two article rules per group, subject to availability. No replacement is drawn for an unsuccessful check.

## Selection before model calls

The [Steam review service](https://partner.steamgames.com/doc/webapi/IUserReviewsService) and [Steam news service](https://partner.steamgames.com/doc/webapi/ISteamNews) supply different populations. Read [Steam's API terms](https://steamcommunity.com/dev/apiterms) and the source-specific collection notes before repeating a capture. Each job uses a single paced Steam reader. A review request returns up to 100 rows. A news request returns up to 60 items from the Steam Community Announcements feed. External news, mismatched applications and unparseable inputs stay out. For reviews the creation and update times must both fall within the window. The field cutoff is 2026-12-15 00:00 UTC. A later fetch time is retained separately.

| Set | How games entered the sample | How we selected source material |
| --- | --- | --- |
| Original 1,244 games | The historical Roguelike Deckbuilder frame includes the earlier focus games, then strata based on review volume and a second card tag. See the [seed list](../../eval/v04/field/seed-apps.json). | The 280-game sample and 41 additional linked titles received all seven requests. The other 923 received announcement and recent English and Simplified Chinese pages. A full recent page triggered positive and negative review pages for that language. |
| Five depth samples | [Discovery and screening](casual-discovery.md) chose 80 games per group. | Same adaptive pages. Interleave language and vote buckets for 26 slots, reserve up to six slots for deterministic exploration, allow up to 12 announcement windows and favor distinct posts. |
| Five lighter samples | Remaining 5,656 titles in the additional groups. | Three pages per title. Keep up to six gameplay-focused review windows and two announcement windows. |
| Discussions | [Original cohort](community.md) and [additional groups](casual-forum.md). | Verify the game association and publication context, then use the dedicated post sample. Preserve uncertainty about pre-release builds. |
| Gameplay rules | [Article identity and selection](wiki.md) has a separate sampling frame. | Require a checked game match and a specific Wikipedia revision. Link every rule to its contributor attribution and revision. |

The [selector](../../scripts/studio/field/selection.py) uses one- or two-sentence windows. It rejects unsafe content, repeated passages, overlapping spans and unsuitable formatting. The first draw for the original games selects up to nine windows per vote-filtered review cell, up to four per recent cell and up to 20 announcement windows. Some review slots use a deterministic hash order beyond the highest lexical ranks. A separate supplemental draw uses remaining review windows ranked at least two and announcement windows ranked at least three. A post or review contributes at most one passage. An announcement can supply two disjoint passages. Only the first pass counts the input pages.

Review IDs are hashed within each game for duplicate checks. We also check content digests and normalized repeated passages. These checks cannot deduplicate people, identify every cross-post or resolve sarcasm. An account may refer to an earlier release or another mode. The [listing study](catalog.md) measures how much of the named loop is explicit in the catalog description. The discovery group is useful for sampling but insufficient for inferring mechanics.

### How much text entered the pipeline?

The Steam reader received **597,497 reviews and 104,691 news items** from 24,222 page requests. After input checks and removal of overlapping IDs or identical content within each title, the frame contained 545,678 reviews and 100,022 news items. A news item can be an event or sale announcement. It needs a further check for a relevant gameplay change. A review can describe several mechanics. These counts say nothing about how many distinct people we reached.

The table includes [both review updates](updates.md#use-the-two-historical-updates). The last three columns count Steam review passages and notes only. The mean includes games with zero indexed reviews.

| Discovery group | Games | Distinct news items | Distinct reviews | Review passages sampled | Review notes indexed | Notes per game |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Deckbuilder | 1,244 | 21,913 | 108,040 | 65,802 | 6,808 | 5.47 |
| Puzzle | 1,244 | 15,820 | 127,878 | 10,458 | 1,753 | 1.41 |
| Management | 1,244 | 22,876 | 96,838 | 9,715 | 1,433 | 1.15 |
| Idle | 1,244 | 18,293 | 106,375 | 10,529 | 1,561 | 1.25 |
| Arcade | 1,244 | 13,048 | 68,614 | 9,649 | 1,408 | 1.13 |
| Tabletop | 1,080 | 8,072 | 37,933 | 6,998 | 885 | 0.82 |
| **All groups** | **7,300** | **100,022** | **545,678** | **113,151** | **13,848** | **1.90** |

The supplementary pass reused pages from the original group. That group therefore received more opportunities to extract observations even though puzzles supplied more distinct reviews. A separate 2,740 public posts came from discussions covering 172 titles. The Wikipedia sample has its [own frame](wiki.md).

In the **original study**, before either review update, the sampler found 491,785 eligible windows across Steam and discussions. It sent **136,708** windows to extraction. The original draw supplied 28,030, the supplement 56,934, the five new groups 49,353 and discussions 2,391. Across these windows 85,213 initial proposals yielded 80,767 aligned candidates, of which 52,308 passed the passage check. At this point 29,327 had eligible index and field verdicts. Further exclusions include edition-wide duplicates, competing field judgments, admission, precision and assessor holds. The [released observations](data.md) use the final decisions.

Inspect `input`, `by_genre` and `outcomes` in the [audit](../../eval/v04/field/audit.json). For one title, see the [per-game table](../../eval/v04/field/by-game.tsv). Both the initial draw and the supplement have their own entries in the [sampling plans](../../eval/v04/field/sampling.jsonl). Only the initial draw contributes page counts.

### Why does a game with hundreds of reviews have one note?

For *Hexcells* we collected 200 distinct Steam review texts, selected six passages and kept one observation. The player reported that restarting helped them notice information they had missed. All six candidate statements passed the source support check. The independent indexing step disagreed with three topic labels, could not locate a supporting phrase for one and skipped one. Those five candidates stayed out of the index. We cannot infer that the other 199 reviews had nothing useful to say.

The [title lookup](reviews.csv) covers all 7,300 games with both historical updates applied. Search by game name or Steam AppID. `review_inputs` counts distinct texts in this capture. `sampled_passages` counts excerpts selected for extraction. `steam_notes` is the sum of `new_notes` and `earlier_notes`. `review_topics` counts distinct topics across the indexed Steam texts for the game. All four measures exclude discussions and developer announcements.

| Sampling plan | Games | Review texts collected | Passages sampled | Review notes indexed | Mean notes per game | Median |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Light, up to six passages per game | 5,656 | 327,330 | 27,885 | 4,566 | 0.81 | 1 |
| Depth, 80 games per additional group | 400 | 110,308 | 19,464 | 2,474 | 6.19 | 5 |
| Original deckbuilding group | 1,244 | 108,040 | 65,802 | 6,808 | 5.47 | 1 |
| **All games** | **7,300** | **545,678** | **113,151** | **13,848** | **1.90** | **1** |

The [selection code](../../scripts/studio/field/selection.py) gave the light sample a small allowance to cover more games. Even among the 4,328 light titles with ten or more collected reviews, none could reach ten indexed reviews under that cap. The depth sample started with up to 32 review passages per game. Two later passes revisited 133 of its games. The original group had a different sampling plan and an additional draw. Differences between groups reflect these choices as well as the available reviews.

**Where did the zeroes come from?** Of 3,218 titles without an indexed Steam review, 236 had no distinct Steam review text in this capture. Another 201 had text but no selected passage. The remaining 2,781 had at least one selected passage but no retained review note. Across just the 4,082 games with an indexed Steam review, the mean rises to 3.39 and the median to two. Including 205 discussion notes raises the player evidence totals to 14,053 observations across 4,099 games.

### How many passages survived review?

The [study ledger](../../eval/v04/field/audit.json) separates Steam reviews from news and discussions under `screening_flow.all.review`. On the first 105,686 review passages, the extractor proposed 69,912 observations. After checking quotations, 66,504 remained. Of those, 43,668 passed the source support check and 26,799 passed the topic and field checks. After [the remaining checks](quality.md), 13,023 entered the study edition. A discarded passage may still contain a different usable observation.

| Source of review notes | Passages sampled in v0.4 | Added to the index |
| --- | ---: | ---: |
| [Earlier edition](../v03/diner/data.md) | — | 88 |
| [Study](../../eval/v04/field/audit.json) | 105,686 | 13,023 |
| [First update](backfill.md) | 2,880 | 299 |
| [Second update](depth-round.md) | 4,585 | 438 |
| **Combined edition** | **113,151** | **13,848** |

These updates used previously unsampled passages from the same captures. The three v0.4 runs retained 13,760 of 113,151 sampled passages (12.2%). The 88 earlier records belong only in the index total. A review note can suggest a design hypothesis. A handful of selected notes cannot measure how common a reaction is.

To check the [chart](review-flow.svg) and [CSV](reviews.csv) from the repository root, use Python and the public ledgers. Add `--write` to regenerate both files. The last two commands trace one accepted and one withheld *Hexcells* example.

```sh
python -I scripts/studio/field/review_counts.py
python -I scripts/studio/field/lineage.py g265890-r1c5690a7d8a0a9-2b3bf2f549
python -I scripts/studio/field/lineage.py g265890-r1dc81d13388ec3-793b2c36f9
```

### How many separate accounts back a title?

In the per-game table, `player_notes` counts retained observations. The `player_documents` column counts distinct source text hashes among reviews and public discussions. Two passages from one review can support different notes but count once toward document depth. The same text appearing twice also counts once. An author could write more than one text. This measure cannot establish how many people wrote independently.

The explorer's **3+ player texts** filter finds games with more than a single anecdote. **10+ reviews, 3+ topics** uses only retained Steam reviews and the union of their mechanic topics. These filters cover the complete edition, including earlier records. The [allocation experiment](expansion-plan.md) uses only the new review sample so the gain from spending more on one cohort is measurable.

## Small private run

Use the project environment after `uv sync --frozen`. Start with one of the additional titles to exercise collection and metered annotation. The first command following setup contacts Steam only. The second sends selected passages to DeepSeek. Review account limits and the [cost notes](costs.md) before opting in. Keep credentials in a trusted environment outside the repository. Avoid sharing a terminal log that contains raw player text.

```sh
umask 077
work=$(mktemp -d)
run_funatlas_field() {
  local module=$1
  shift
  uv run --frozen python -m "scripts.studio.field.$module" "$@"
}
cohort=(--catalog eval/v04/casual/candidates.jsonl --screened eval/v04/casual/catalog.jsonl)
run_funatlas_field casual "${cohort[@]}" --capture "$work/casual-steam" --apps 544730 --acquire --live
run_funatlas_field casual "${cohort[@]}" --capture "$work/casual-steam" --apps 544730 \
  --production "$work/production" --workers 1 --live
```

The examples use Bash. Inspect `plan-casual-544730.json` in the production directory to see counts, passage quotas and batch hashes. The `refined-*` file is an intermediate artifact. Release still requires edition-wide duplicate checks, two admission checks, a separate precision check and application of independent editorial decisions. The command records requests by input digest and stops on a deployment or budget mismatch. It can resume with the same private files and settings. Use a new working directory for a changed cutoff or model.

The small run uses the historical window. For a later window on an existing edition use the [review and approval procedure](updates.md). It supports capturing, inspecting and approving exact additions and choosing a previous edition. A project conversation cannot publish observations.

## Reconstructing the full research protocol

This section is for operators. The private working tree contains source passages, model outputs and judgments that are absent from the release. Choose a fresh private directory for a new run, decide an explicit research budget and use the Bash function and cohort arguments above. Do not reuse an approved release's assessments for different records or changed statements.

### Collect and annotate

Follow the instructions for [catalog selection](casual-discovery.md), [community posts](community.md), [additional discussions](casual-forum.md) and [article matches](wiki.md). The Steam commands below use the bundled membership, fixed seed and cutoffs. A network run today can return a different historical sample. Each worker pool below concerns annotation. Run the Steam capture phases sequentially so they share a single request budget.

```sh
linked=$(python -c 'import json; print(*json.load(open("eval/v04/field/seed-apps.json"))["linked"])')
run_funatlas_field capture --out "$work/steam" --size 280 --also $linked --live
run_funatlas_field capture --out "$work/steam" --size 280 --also $linked --tail --live
base=(--capture "$work/steam" --out "$work/production")
first="$work/community/inputs.jsonl"
extra="$work/casual-forum/inputs.jsonl"

run_funatlas_field run "${base[@]}" --live
run_funatlas_field run "${base[@]}" --supplement --live
run_funatlas_field run --forum "$first" --out "$work/production" --live
run_funatlas_field assessment "${base[@]}" --live
run_funatlas_field assessment "${base[@]}" --supplement --live
run_funatlas_field assessment "${base[@]}" --forum "$first" --live
run_funatlas_field challenge "${base[@]}" --stage steam --live
run_funatlas_field challenge "${base[@]}" --stage supplement --live
run_funatlas_field challenge "${base[@]}" --stage forum --forum "$first" --live
run_funatlas_field refine "${base[@]}" --forum "$first" --live

more=("${cohort[@]}" --capture "$work/casual-steam" --production "$work/production")
run_funatlas_field casual "${more[@]}" --stream --depth-only --live
run_funatlas_field casual "${more[@]}" --stream --light-only --live
run_funatlas_field casual "${more[@]}" --discussions "$extra" --live
cat "$first" "$extra" > "$work/forums.jsonl"
run_funatlas_field progress --capture "$work/steam" --extra "$work/casual-steam" \
  --casual eval/v04/casual --production "$work/production" --forum "$work/forums.jsonl"
```

The first three passes use the historical catalog. Complete them before adding the five other groups. Each type of pass has its own application-level plan. The [progress command](../../scripts/studio/field/progress.py) counts complete pages, extraction batches, proposals and checks separately. It can read a running job. Its provisional figure precedes edition-wide filtering.

The initial annotation proposes an English observation linked to a source interval. Later calls check alignment, support and scope. A separate source-only reading proposes facets. The field check looks for support for the local mechanic, situation and response. Disputed optional reactions can become unassessed. For terminology and examples of residual errors see the [source-first assessments](precision-audits.md). Model roles share a provider and can repeat the same error.

A complete, valid response is recoverable by its request digest. A changed prompt, deployment, source or quota can invalidate replay. On interrupted runs keep the private files and resume the same command. The bulk cross-genre, admission and precision clients retry a gateway 502 once after four seconds. Each attempt reserves budget, including the first unresolved request. Throttling, credentials, a changed deployment, an over-budget request and an ambiguous timeout do not trigger this policy. Reviews, policy checks and extractions can have their own explicit handling of invalid or incomplete returned content.

### Rebuild the edition

The following commands replay a matching private archive after the article, policy and assistant assessments are available. Each destination must be new. The read-only source tree supplies the exact assessment sheets and frozen policies. The first replay always runs offline. Add `--live` to the model stages only when acquiring missing receipts for a new study.

```sh
run_funatlas_field wiki_rules --input "$work/wiki/import.jsonl" --private "$work/production" \
  --output "$work/wiki-final" --holds eval/v04/wiki/validation.tsv
sources=(--capture "$work/steam" --extra "$work/casual-steam" --forum "$work/forums.jsonl")
run_funatlas_field release "${sources[@]}" --production "$work/production" --casual eval/v04/casual \
  --rules "$work/wiki-final/rules.jsonl" --workers 2 --output "$work/all-base"
run_funatlas_field admit_build "${sources[@]}" --input "$work/all-base" --output "$work/all-admitted" \
  --private "$work/production" --publish
checks=(--private "$work" --input "$work/all-admitted" --forum "$work/forums.jsonl")
run_funatlas_field qualified "${checks[@]}" --output "$work/qualified"
run_funatlas_field qualified "${checks[@]}" --candidate "$work/qualified" --publish --output "$work/release"
run_funatlas_field contrasts --root "$work/release" --private "$work/production" \
  --review eval/v04/field/view-review.tsv --out "$work/views-final"
run_funatlas_field chronology --root "$work/release" --private "$work" --out "$work/chronology.jsonl"
run_funatlas_field chronology_audit --root "$work/views-final" --ledger "$work/chronology.jsonl" \
  --sheet eval/v04/field/chronology-review.tsv --decisions "$work/release" --out "$work/final"
```

`--publish` in these commands applies the registered editorial exclusions in a local folder. It never changes a remote repository or the live index. `release --preview` is useful for development and explicitly permits missing groups. A preview cannot establish full candidate coverage.

For a fresh study, freeze the sampling frame, thresholds, model deployment, test population and exposure mask first. A reviewer reads all sampled source passages before seeing the proposed annotations. The [admission study](admission.md), [precision plan](precision-plan.md), [extra discussion review](discussion-plan.md) and [chronology protocol](chronology.md) describe the separate decisions. The precision sample writer uses exclusive creation so a rerun cannot silently replace the chosen items. Additional discussions have a separate review because the original plan allocated forum slots only to the deckbuilder cohort. Publish the initial denominators, even when errors are removed.

The last two link types require individual judgments in addition to model screening. Opposite local reactions must describe a common feature. A player report and a change must describe a shared operation or obstacle. The chronology review hides the dates during semantic assessment. The retained dates support ordering only.

### Check repeatability

The [replay benchmark](replay-bench.json) used the same 228 private jobs, a fixed job order and four runs with worker counts 1, 2, 2 and 1. The output digests agreed across runs. Mean elapsed time fell from 68.34 to 50.76 seconds on a four-vCPU machine. This 1.35x speedup concerns local validation and receipt replay. Steam collection is paced and provider response time is a separate constraint.

The public [audit](../../scripts/studio/field/audit.py) checks per-channel page counts, overlap, quotas, policy inputs, metering receipts, source digests, editorial exclusions, paired observations and edition hashes. `make studio-field` reruns that reconciliation offline. The included source hashes support integrity checks. They cannot prove what a missing web page used to say, that a label was correct, that two accounts were independent or that a player's explanation of their experience was causal.
