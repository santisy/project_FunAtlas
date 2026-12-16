# FunAtlas game design evidence

A player recommends **Catan Universe** and also reports a ten-second wait to roll while their turn clock runs down. This raises a concrete question for another game. Should a turn timer run while input is locked? A designer can reproduce the lock, compare active and paused clocks and ask whether the player had enough time to act. The report alone cannot tell us what caused the delay or which clock players would prefer.

This data archive keeps game recommendations, reports about a specific interaction, developer announcements and gameplay descriptions separate. It includes an audit trail for following a candidate from sampling to a retained observation or a rejection. The same evidence keys work in FunAtlas's game design tools.

## Choose a snapshot

The main tables describe the 15,487 records available to the original game makers. Two separate historical updates add 737 Steam records under the same sampling cutoff. Apply the [first update](../../eval/v04/backfill/update.json) and then the [second](../../eval/v04/depth-round/update.json) to obtain the combined edition. For each update, read `observations` in order, join `note.key` to the update's `screening` dictionary and preserve its source, evidence span and parent digest. Both updates use titles already in the catalog. The combined edition has 16,224 records, of which 14,053 are player observations.

Consult the [first selection plan](backfill-plan.md), [second selection plan](depth-round-plan.md) and [local retrieval protocol](depth-search-plan.md) for the design of the comparison. The [question set](../../eval/v04/depth-round/questions.tsv), [search results](../../eval/v04/depth-round/search.json), [masked judgments](../../eval/v04/depth-round/support.tsv) and [scores](../../eval/v04/depth-round/support.json) let readers separate newly answerable questions from existing coverage. The questions were written from new statements, which favors the combined edition.

The [MCP comparison](../../eval/v04/depth-round/mcp.json) records the same 25 questions in two search modes against the combined index. Each row includes the filters sent to the agent tool, the returned keys in order and the digest of their inspection. A position of zero means the designated key was absent from the returned results. The source archive includes the replay code.

The standalone checker validates files against the supplied manifest and matches the field observations, Wikipedia rules and linked comparisons to the exported tables. The earlier 233 notes and 717 store leads lack a second complete content ledger in this archive. The manifest detects changes relative to the distributed files. Verify the outer archive checksum separately against a trusted copy.

## Try it offline

In the data ZIP, `context/` mirrors the original research plans and the files they cite so their links and recorded checksums both work offline. Some cited tables also appear in the audit folders. Count each observation once by its key. The reference code in this folder is for reading. Use the full source package to execute the studies.

From the extracted archive root, run the following with Python 3.11 or later. No additional libraries, provider keys or database are needed.

```sh
python - <<'PY'
import json
from pathlib import Path

version = json.loads(Path("version.json").read_bytes())
print(version["dataset"], version["counts"])
with open("evidence.jsonl", encoding="utf-8") as file:
    account = next(x for x in map(json.loads, file)
                   if x["key"] == "g544730-r0abaf730568148-8f4bb32d19")
print(account["game"], account["recorded"])
print(account["recommended"], account["experience"]["stance"])
print(account["statement"], account["limit"])
print(account["url"], account["span"])
PY
```

The expected pair is `True negative`. The first value is the recommendation attached to the full review. The second is the model's reading of the reaction to that interaction. The [calibration sheet](../../eval/v04/field/precision-calibration.tsv) records a separate assistant's source check for the same key. This example illustrates why a filter for negative reviews would miss some actionable criticism.

To reproduce the sampling figures, run `python audit/yield_report.py`. Compare the output with `sample_yield` in [the audit](../../eval/v04/field/audit.json). On systems with GNU coreutils, `sha256sum -c CHECKSUMS.sha256` checks archive contents against the included manifest. Verify the outer archive digest against a trusted copy before running any bundled code.

Before importing the tables, run `python -I audit/table_check.py`. It compares every CSV row with JSON Lines, follows every game and study reference, checks both ends of player comparisons and developer links, and reconciles the screening histories and counts. It uses the standard library. The release build also validates each row against its JSON Schema. To repeat that step in an environment with `jsonschema` installed, add `--schemas`. These checks verify the delivered files and their relationships. They cannot decide whether an observation describes play accurately.

### What gets lost when we filter reviews?

See `sample_yield.reviews` for an offline comparison inside this edition's new Steam observations. It holds the selected notes fixed. It cannot tell us which alternative passages a fresh collection with a different budget would select.

| Entry | Reading the result |
| --- | --- |
| `by_sampling_bucket` | Follow eligible review windows through selection and publication by source language and sampling vote. Recent and vote-filtered windows share a bucket. A supplemental draw uses the same pool. |
| `schinese_over_english` | How many games and game–topic pairs would disappear if we kept only English Steam reviews? The reverse view uses `english_over_schinese`. |
| `criticism_in_recommended_over_not_recommended` | Restrict to locally negative reactions with a recorded vote. What does an overall recommendation add to the set of complaints? |
| `praise_in_not_recommended_over_recommended` | Apply the corresponding check to positive reactions in reviews that advise against buying the game. |

Two records about the same game's timing count once toward its timing coverage. A new timing example can add coverage to a game that already has a price example. In a shared game–topic pair the accounts can concern different actions. Missing votes, mixed reactions and unassessed reactions do not enter either opinion comparison. A prior source reused for a new observation can lack a stored vote even when the sampling stream recorded a direction. `without_source_vote` counts these cases.

The explorer includes earlier editions too. Under **How it works**, select a language group or a cell of the vote table to read the contributing accounts. Coverage groups refer to the entire snapshot. A source language or year filter then narrows the individual records shown.

### What happened to the sampled passages?

Open **How it works** and find **Where did the passages go?**. Choose a discovery group and source. The first line counts source items before selection. The first bar counts selected passages. One announcement can contribute two passages. Each later row gives the remaining count and how many passages stopped there. The link opens exactly the final set for that combination. Older editions, store listings and Wikipedia have separate histories.

In the [audit](../../eval/v04/field/audit.json), `screening_flow.puzzle.review` is the history of Steam review passages from the puzzle group. Use `all` for either dimension to combine groups or sources. For instance, `screening_flow.all.discussion` includes every discussion sample. Each selected passage occurs once in those counts even if a request was retried.

An eligible field check can still leave conflicts between fields, an unsupported subject, repeated text or a privacy concern. Those exclusions and prior holds precede admission. The precision step starts after the two admission checks and their own editorial holds. The last row removes known defects from the individual checks that passed. Look up a passage in the [decision ledger](../../eval/v04/field/decisions.tsv) to inspect its specific outcome.

The cost beside the table applies to the selected group across all three sources. A cross-source request can cover both reviews and announcements. Charges stay with whole requests, including the ones that yielded no published observations. Group totals appear under `pipeline_receipts.by_genre`, with a separate `shared` amount for requests crossing group boundaries.

### How do I inspect disagreements?

The 35 published pairs preserve their first editorial dispositions. Join on `positive` and `negative` in the [second readings](../../eval/v04/contrast/review.json). For each released pair, `masked_pass` and `rationale` describe an independent assistant's assessment without the proposed label. Twenty-one were supported twice. Fourteen drew objections. The other 54 records in the file were rejected in the first review and remain outside the contrast index. The [comparison plan](contrast-plan.md) and [masked judgments](../../eval/v04/contrast/judgments.tsv) explain the initial selection and what the assessor could see.

### How should a second pass be allocated?

Open **How it works** and find **Which games would you read next?**. Set a passage limit, then switch from **Deep coverage** to **First review for a game**. The same reading order can favor one goal and leave the other untouched.

From the extracted data archive, run `python -I audit/expansion.py`. The result should equal `expansion` in the [audit](../../eval/v04/field/audit.json). The [registered rules](expansion-plan.md) compare whole supplemental packages for the original group. All outcomes are held fixed. This exercise is retrospective.

In the [input table](../../eval/v04/field/expansion.tsv) the first seven columns are the only information used for selection. They record the AppID, catalog review count (−1 if unavailable), clear listing flag, first-pass review candidates, distinct retained review documents, distinct topics and supplemental package size. The remaining columns record supplemental review notes, additional distinct documents, additional topics and direct charges in hundred-millionths of one yuan. Document identity uses the normalized content digest within a game. Identical text counts once. Distinct documents may still describe similar experiences.

## Where to look

Each primary table is available as UTF-8 JSON Lines, quoted CSV and a JSON Schema. Use JSON Lines for computation. In CSV, nested objects and arrays are JSON strings, missing scalar values are blank and a leading apostrophe guards spreadsheet formulas. Join on integer `app` and string `key`. Titles can change. Treat the dataset digest and the evidence key as the complete reference.

| Table | Unit | Useful fields |
| --- | --- | --- |
| `games.jsonl` | One Steam AppID | `genre`, `tags`, `lead_keys`, `note_keys`, `store`. An empty key list means that layer has no retained evidence. `reviews` is a catalog count. |
| `evidence.jsonl` | One attributed note or store lead | `kind`, `source`, `statement`, `limit`, `topics`, `experience`, `screening`, `relation`, `url`, `recorded`, `edited`, `retrieved`, `digest`, `span`. |
| `contrasts.jsonl` | Two accounts about one game | `positive` and `negative` link to evidence keys. Read both conditions and limits before transferring a trade-off. |
| `timeline.jsonl` | A dated announcement and a player account | `change` and `review` link to evidence keys. A shared operation or obstacle does not establish that a developer saw the review or resolved it. |
| `studies.jsonl` | A prior design study | Recorded hypotheses, linked support and counterexamples from earlier work. These are illustrative cases. |

`version.json` identifies the data and vector editions. The top-level tables include prior editions. [field/observations.jsonl](../../src/funatlas/data/field/observations.jsonl) contains just this edition's new Steam and discussion rows. [wiki/rules.jsonl](../../src/funatlas/data/field/rules.jsonl) contains its Wikipedia additions. Use [field/manifest.json](../../src/funatlas/data/field/manifest.json) for the parent digest, cutoff and component hashes. The historical internal edition name `deckbuilding-v04` covers all six discovery groups.

## How to read an observation

- A store listing can suggest an interaction to investigate. It cannot demonstrate play, satisfaction, player retention or a specific build's behavior.
- A player account may concern a different build, a hardware issue or a misunderstood rule. `experience.mechanic` describes the interaction. Optional condition and response fields are short search cues. Check the full statement before using them. For example, a timer draining during a roll lock does not mean that the lock started the timer. `unassessed` leaves appraisal open. A missing field gives no evidence of absence.
- An announcement identifies what a developer reported and when. A linked change can help locate a version to test. Announcement dates can differ from deployment dates.
- A public discussion can refer to a demo. Use the post's recorded date, discussion context and limitation. Two posts could come from the same person. The export contains no author index.
- A Wikipedia rule summarizes a particular article revision. It has a separate identity check and separate editorial review. Its revision is an article version. See [the attribution notice](wiki-notice.md) before reuse.

The six groups are sampling frames. Store tags overlap. The five additional groups each include an 80-title depth sample and a larger, more lightly sampled set. Some titles have only catalog metadata. See [coverage by game](../../eval/v04/field/by-game.tsv) for listing assessment, input sizes, retained observations, perspectives and change links. Check how many games have the relevant kind of evidence before drawing a comparison. A higher record count can reflect the sampling budget or the number of available sources.

## Which games have evidence for a mechanic?

The offline explorer's mechanics table and `topic_coverage` in [the audit](../../eval/v04/field/audit.json) count distinct games in each group. For example, `topic_coverage.players.recovery.puzzle` requires at least one player account tagged with recovery. Two matching accounts about one game count once. A store description about recovery accompanied by a player account about controls does not qualify. Changing the source to `announcement` asks the same question about developer updates. A zero means the sample has no matching records.

Switch the coverage chart to **Condition and response** to see accounts with both fields filled in. Each number counts distinct games. Follow a bar to read the matching records. These labels mark phrases in a paraphrase. They may overlap or describe a reported consequence. They cannot establish how often the event occurred, what caused it or whether it changed enjoyment. Many useful observations have no such labels.

## How recent are the accounts?

The [audit](../../eval/v04/field/audit.json) includes `source_coverage` by game group for the entire edition, including older layers. The source year comes from the original UTC publication time. A later edit or collection never moves an old review into a newer year. The last year runs through the snapshot cutoff. Some accounts describe early access or a prototype. A current article revision can describe an older rule.

Recompute the title and record counts from the extracted tables with Python.

```sh
python - <<'PY'
import json
from pathlib import Path

groups = json.loads(Path("audit/audit.json").read_bytes())["source_coverage"]
with open("evidence.jsonl", encoding="utf-8") as stream:
    players = [r for r in map(json.loads, stream) if r["source"] in ("review", "discussion")]
for genre, stats in groups.items():
    published = str(stats["cutoff_year"]) + "-"
    apps = [r["app"] for r in players
            if r["genre"] == genre and (r.get("recorded") or "").startswith(published)]
    assert len(apps) == stats["players_in_cutoff_year"]
    assert len(set(apps)) == stats["with_players_in_cutoff_year"]
    print(genre, len(set(apps)), "games,", len(apps), "player accounts")
PY
```

## Trace the checks

These commands work offline from the extracted data archive.

```sh
python -I audit/lineage.py g544730-r0abaf730568148-8f4bb32d19
python -I audit/lineage.py g3084370-r646a8e507a7dfc-8f15c5fa03
python -I audit/lineage.py g2113050-r86752425e9a88d-86752425e9
```

The first trace ends in publication. The second shows why an earlier candidate was held. A player described a preview of a bounce, while the extraction incorrectly described an experienced collision. Two model checks had approved it. The independent source assessment changed the outcome.

Add `--json` for the linked receipt hashes, model fingerprint, token usage and any published observation. A receipt can include other candidates in the same batch. Summing receipts across traces will overcount costs. This reader checks file digests against the bundled audit and joins by exact key. It covers new Steam and discussion candidates. Article adaptations and records from earlier editions have separate histories.

The third example was checked in a group of three, then two, then alone. The first two attempts ran out of output tokens. [Split histories](../../eval/v04/field/split-retries.tsv) preserve the initial and optional intermediate request digests alongside the final one. Only the final request can supply a vote for that candidate. In `split_recovery` the audit counts candidates and published observations once even if the checker split the group twice. A game counted as having only recovered notes can still have older material or article adaptations.

The [screening index](../../src/funatlas/data/field/screening.json) also travels with each of those published records in `evidence.jsonl` and in MCP `inspect_evidence`. The two flags can overlap. `appraisal_disputed` means two readings disagreed about the local response. `appraisal_unsupported` means the field check could not support that appraisal. Either flag leaves the structured stance unassessed. The source can still support a narrow statement about the interaction. `assistant_checks` names supplementary assessment sheets where that key passed. An empty list means there is no additional assessment to cite. `final_request_sha256` locates the final model request in the precision ledger. The speaker, timing, applicable build and missing context still matter.

1. Locate the evidence key in [the decision ledger](../../eval/v04/field/decisions.tsv). A row records its game, sample, stage, batch, checks and outcome. Each batch leads to [the acquisition plan](../../eval/v04/field/sampling.jsonl) and [metered receipts](../../eval/v04/field/receipts.jsonl).
2. For new observations, check [independent tags and field checks](../../eval/v04/field/refinement.jsonl), [admission](../../eval/v04/field/admission.jsonl) and [the final model review](../../eval/v04/field/precision.jsonl). Truncated and malformed final verdicts cannot authorize publication. Request and response hashes support joins and tamper checks. They cannot certify the truth of text.
3. Read [the calibration decisions](../../eval/v04/field/precision-calibration.tsv), [the held-out assessment](../../eval/v04/field/precision-test.tsv) and [the additional discussion review](../../eval/v04/field/discussion-review.tsv). These are assistant judgments. They sample different populations. Failures stay visible in the assessment sheets and are excluded from retained evidence. Most individual records have model checks only.
4. For the separate article pipeline see [the revision list](../../eval/v04/wiki/references.jsonl), [audit](../../eval/v04/wiki/audit.json) and [validation sheet](../../eval/v04/wiki/validation.tsv). For listing relevance see [the sampling plan](catalog-plan.md) and [listing checks](../../eval/v04/casual/loop-audit.json).
5. The [source recheck](../../eval/v04/field/source-check.json) records a later attempt to resolve sampled citations. The source URL for a review can point to a bounded API query returning several items or none. Use `normalization` and the SHA-256 of the complete normalized UTF-8 document to identify the source. The passage interval includes its first byte and excludes its end. Verify its own SHA-256 too. Edits, deletion and changes in API ordering may prevent rechecking.

## Limits and reuse

These samples favor specific interactions, supported languages and sufficiently detailed accounts. Ranking, deliberate exploration, repeated measurements within games and unequal quotas affect the results. Counts cannot estimate sentiment prevalence. Keep proposed causes distinct from observed actions. Automated browser trials establish reachability and reproducible behavior under the tested conditions. Ask people about fun.

The archive contains original structured annotations, paraphrases, source locators, attribution and metering metadata. Raw review, post and announcement bodies, model transcripts, player identities and private votes are omitted. Source owners retain their respective rights. Respect platform terms and source changes before fetching or redistributing material. Wikipedia-derived adaptations are distributed with their [CC BY-SA 4.0 notice](wiki-notice.md). That notice applies specifically to the attributed material.
