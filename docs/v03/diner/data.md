# FunAtlas evidence edition 0.3

Beside each claim, keep the source role, the version or date and the limit on what it supports. A game can have many records. A Steam account is never the unit of analysis. The snapshot is dated 15 December 2026 UTC.

## What is in the files

| Coverage | Count | Interpretation |
| --- | ---: | --- |
| Released titles | 1,244 | Bounded search in one Steam tag |
| Titles with at least one item | 687 | Union of the two overlapping sets below |
| Titles with descriptions | 678 | 717 screened leads to check against gameplay |
| Focus titles | 40 | 233 reviewed notes with links to source spans |
| Developer changes | 145 | A dated claim about a change in a particular context |
| Player accounts | 88 | A report, a reaction or a player's own attribution |
| Titles with catalog metadata alone | 557 | Missing evidence in this snapshot |
| Searchable items for live design questions | 950 | 717 leads plus 233 reviewed notes |
| Historical exercises | 19 | Kept outside live retrieval for compatibility |

The data archive supplies `games`, `evidence` and `studies` in JSON Lines and quoted CSV. JSON Lines is canonical. Each has a JSON Schema. CSV arrays and objects contain JSON, missing values are blank, and spreadsheet formula prefixes are escaped. Join `games.app` to the evidence records through `lead_keys` and `note_keys`. `evidence.kind` identifies the source role. Keep `statement`, `limit`, `relation`, `version` and `url` together. A date records what a developer announced then. A report of enjoyment can coexist with others' frustration.

`bundle/` contains the 11 files read by the service. `depth/decisions.tsv` holds the final 106 editorial decisions. `depth/extraction.jsonl` contains model receipts and selected span digests without raw prompts or bodies. `evaluation/` records search results and the later replay of a design question. `version.json` identifies the data revision and encoder edition. From the extracted archive root run `sha256sum -c CHECKSUMS.sha256` to verify file integrity.

## How this sample was built

The base sample used Steam tag 1091588, US English results, 26 pages and a date cutoff. Removing repeated AppIDs left 2,533 games. Of these, 717 lacked a confirmed date and 572 were dated after the cutoff. The 1,244 eligible titles retained the tag among the first twenty tags. Screening the store descriptions produced 717 bounded leads. The original 32 focus games supplied 49 change records and 78 player accounts. The full base sampling and exclusion log is in `docs/v02/data.md` in the source package.

This version preserves those files. It adds eight focus games selected from the same catalog for coverage of cooking, shopping, inventory and sequencing. They are Omelet You Cook, Hungry Horrors, Goblin Sushi, Sushiamo, Luck be a Landlord, Backpack Hero, Backpack Battles and Cat God Ranch. Selection was purposive. The sample cannot estimate genre frequencies or a causal link to commercial success.

1. Capture four streams for each of the eight games and recheck announcements for 16 existing titles. The 48 bounded requests cover listings, news and English and Simplified Chinese review batches. Reused announcements require matching content hashes and news IDs. This expansion takes new player evidence only from the English channel. The source formats are documented by [Steam News](https://partner.steamgames.com/doc/webapi/ISteamNews) and [Steam User Reviews](https://partner.steamgames.com/doc/store/getreviews).
2. Normalize and split the text, reject promotional material and overlaps, and keep exact UTF-8 byte offsets. Rank fragments by mechanic terms and numbers. Limit the input per game to 30 announcement fragments and 10 account fragments, with at most one fragment per review. These heuristics favor concrete, concise English descriptions. Absence is a coverage gap.
3. DeepSeek Flash received 632 candidate fragments in 20 initial requests and 194 repeated exposures in six retries. The validator checks fragment identity, source role, allowed taxonomy, attribution, numbers, record schema and limits. It retained 208 distinct candidate spans across both attempts. It recorded 174 rejection events, including malformed output. That counter is not a sample of 174 unique sources.
4. Editorial review retained 105 of the 208 spans and added one independently selected span, `sushi` fragment 15. The final ledger has 96 dated changes and 10 player accounts across 17 games. Statements and limitations were edited. No independent human double annotation took place. A valid byte range proves location, while the interpretation remains open to correction.
5. Reconstruct every selected span against the locally held body, resolve its source digest and check cross-file consistency. A clean rebuild reproduced the distributed delta byte for byte. The 1,731 source versions in this edition include records with no retained claims. The distributed bundle excludes raw reviews, entire news bodies, user profiles, machine credentials and vote records.

## Reproduction

The source archive contains `scripts/studio/depth_capture.py`, `depth_extract.py` and `depth_release.py`. `src/funatlas/studio/depth.py` composes the original pack and the checked delta in a temporary directory. `funatlas-studio --current stats` checks the packaged edition without Steam or a model. The database installer creates a distinct head for it. Retrieval uses a pinned local encoder only for embeddings. All generative judgments in the new capture used hosted DeepSeek Flash.

For custodians with the exact private capture, `python -m scripts.studio.depth_release --capture CAPTURE --out NEW_DIRECTORY` verifies the fragments without another model call. Public users can reproduce the index and saved evaluations from the release. A new network capture may differ or be unavailable. The span check is designed to stop on drift. New capture and extraction commands require explicit live mode and extraction is metered.

A vote or objection must remain a dated observation until a reviewer can identify its scope and a meaningful test. Revisions start in a new candidate pack. Preserve the prior version and run the saved retrieval and dialogue cases before changing the active edition. Votes never overwrite a rule.

No license or redistribution clearance is implied for third-party material. This is a review candidate with English annotations, digests and source locators.
