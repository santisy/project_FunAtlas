---
pretty_name: FunAtlas game design references
language:
- en
tags:
- games
- game-design
- information-retrieval
- mcp
size_categories:
- 10K<n<100K
configs:
- config_name: references
  default: true
  data_files:
  - split: train
    path: references.parquet
- config_name: games
  data_files:
  - split: train
    path: games.parquet
- config_name: questions
  data_files:
  - split: train
    path: questions.parquet
- config_name: links
  data_files:
  - split: train
    path: links.parquet
---

# FunAtlas game design references

FunAtlas gives game makers examples they can check. A player who restarted a long puzzle after a wrong input described the lack of undo as a problem. That account can motivate a test of how much progress one slip costs. It cannot estimate how many players would quit.

This edition includes **19,329 English reference notes about 4,912 games**. The source collection closed on 15 December 2026 UTC. Dates in a note can be much earlier. The four tables can be used independently of the [MCP server](https://github.com/santisy/project_FunAtlas/tree/main/scripts/companion). A separate playtester records what happens in a maker's own build. Project decisions, votes and private playtests stay out of these tables.

## Try a question

Run this example in a downloaded copy of the dataset. For a hosted copy, set `source` to the dataset repository ID. Each configuration has one split named `train` for loading convenience. No evaluation partition or training permission is implied.

```python
from pathlib import Path
from datasets import load_dataset

source = str(Path.cwd())
notes = load_dataset(source, "references", split="train")
by_key = {row["key"]: row for row in notes}
undo = by_key["g2052680-r0c779edc08496d-58ff557d36"]
print(undo["game"], undo["statement"], undo["limit"])

pairs = load_dataset(source, "links", split="train")
for pair in pairs:
    if pair["kind"] == "different_reactions":
        print(pair["game"], pair["mechanic"])
        for side in ("first", "second"):
            note = by_key[pair[side]]
            print(note["recorded"], note["statement"], note["key"])
        break
```

## What the tables contain

| Configuration | Rows | How to use it |
| --- | ---: | --- |
| `references` | 19,329 | Each `key` identifies one paraphrase with a date, source locator, limitations and source role. |
| `games` | 7,300 | Join on the Steam application ID `app`. The 2,388 catalog entries with zero references have no supporting note here. |
| `questions` | 10 | Follow `question_keys` on a note to `key`. Read a possible benefit, risk, competing explanation and proposed test. These are editorial prompts. |
| `links` | 176 | Resolve `first` and `second` against reference keys. Links connect two different documents about the same game. |

**Source roles.** A player account describes an individual report. A developer announcement describes an announced change. A rule summary describes gameplay at a specific Wikipedia revision. `source` distinguishes 16,355 Steam review notes, 205 public discussion notes, 2,307 developer changes and 462 rule summaries. There are 18,989 distinct normalized document digests. Notes from the same document share evidence.

**Fields.** `genre` is one primary catalog group. `topics` can overlap. The six groups cover deckbuilding, puzzles, management, idle games, arcade games and tabletop games. [edition.json](edition.json) lists the group and topic names. `language` describes the source. Statements are in English. The nullable fields `mechanic`, `condition`, `response`, `stance` and `experience_review` qualify player accounts. Only 608 player notes have both a condition and a response. `change` describes an announcement. In 24 cases, `change_context` locates extra material about a motive, a boundary or an earlier state. An empty field means that the information is unavailable here.

**Links.** There are 140 rule and player pairs, 35 pairs of contrasting reactions and one player account connected to an announced change. The links cover 91 games. The dates, versions and circumstances can differ. No link demonstrates causality.

**Traceability.** `source_url` may lead to a search or a changing list of reviews. `document_sha256` and `span` refer to archived, normalized source bytes. Offsets are UTF-8 bytes with the end excluded. The `receipt` identifies a citable record for the corresponding FunAtlas edition. Neither a digest nor a paraphrase can reconstruct the source. `wiki` includes the permanent revision URL, attribution, contributor history, changes and license. Keep that metadata with every Wikipedia-derived row. `discussion` gives the available forum locator.

## How the collection was built

The archive counted 981,295 distinct Steam review texts within games. This edition drew on 545,678 of those, 100,022 announcements, 2,740 public posts and 266 Wikipedia articles. Different sources and collection rounds used different sampling strategies. Some material never reached extraction. A document can yield multiple notes. Counts of inputs and notes measure different things.

Collection used source-specific rules, model extraction, duplicate checks and targeted audits. In later review batches Gemini Decision 2 prioritized passages and DeepSeek Flash drafted and checked claims. Some batches had a sample audit. There was no independent human audit of every row. The current reference selection removes 717 store leads and withholds 68 other rows from a 20,114-record historical snapshot. `admission=local_review` identifies 405 previously held player notes that were reviewed separately for local display. The optional hosted writer applies its own stricter screen. A row's presence here does not authorize sending it to a provider.

[Collection and processing](https://github.com/santisy/project_FunAtlas/blob/main/docs/v05/overview.md) · [Selection and missing data](https://github.com/santisy/project_FunAtlas/blob/main/research/companion/quality.md) · [Reference experiments](https://github.com/santisy/project_FunAtlas/blob/main/research/companion/findings.md)

## Limits and use

These examples support retrieval, attribution checks and design discussion. Coverage is uneven. The median game with Steam review notes has two such notes. Sampling, translation, summarization, title selection and historical builds can affect a result. A long-tail account may be valuable without being representative. Do not infer sales, aggregate satisfaction or the cause of enjoyment from this collection. For evaluations, split by game and source document and keep near-duplicates out of opposing partitions. Questions derived from these records are unsuitable as a blind test of general design ability.

The source edition and checksums are recorded with this dataset. A new reference edition requires evidence and review. The dataset does not incorporate automatically generated project feedback.

See the [attribution notice](wiki-notice.md). Wikipedia-derived material is distributed under CC BY-SA 4.0 with per-row credits. Other third-party rights remain with their holders. No blanket license has been assigned to this collection. No raw review bodies, model credentials or private project logs are included.
