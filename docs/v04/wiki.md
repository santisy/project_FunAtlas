# English Wikipedia gameplay evidence

A player review can tell us that a particular rule felt unfair. An encyclopedia can help identify the rule that review may refer to. FunAtlas keeps those two observations separate. A gameplay description supplies a secondary account of a mechanic in one article revision. It cannot tell us how often a player reacts that way, establish which build they played, or prove that changing the rule will improve their experience.

For example, the [Slay the Spire gameplay article as captured](https://en.wikipedia.org/w/index.php?oldid=1390930165) is credited to [its Wikipedia contributors](https://en.wikipedia.org/w/index.php?curid=56376382&action=history). The [Wikidata item revision](https://www.wikidata.org/w/index.php?oldid=2572283868) links the article to [Steam app 646570](https://store.steampowered.com/app/646570/). These links let a reviewer check the game, source and date independently.

## What was counted

[The coverage ledger](../../eval/v04/wiki/coverage.json) accounts for every released app in the original deckbuilding catalog and every additional [candidate](../../eval/v04/casual/candidates.jsonl), including games that did not receive a note. The denominator uses one primary discovery genre per app. A candidate can have tags across genres.

The 2026-12-15 snapshot retained **266 passages from 7,300 games**. Each is tied to a separate article, revision and Steam app. The 318,667 normalized UTF-8 bytes remain local. The oldest accepted revision is dated 2024-02-01 and the newest is dated 2026-12-14. Replaying all 266 cached renders reproduced the private import byte for byte.

| Primary discovery group | Games checked | Attributed passages | Coverage | Of the 80 screened titles |
| --- | ---: | ---: | ---: | ---: |
| Roguelike deckbuilding | 1,244 | 35 | 2.81% | Different base sample |
| Puzzle | 1,244 | 121 | 9.73% | 25 |
| Management | 1,244 | 52 | 4.18% | 17 |
| Idle | 1,244 | 8 | 0.64% | 5 |
| Arcade | 1,244 | 36 | 2.89% | 8 |
| Tabletop | 1,080 | 14 | 1.30% | 4 |
| Total | 7,300 | 266 | 3.64% | 59 of 400 |

The count labeled `attributed` means a specific article passed the identity and prose checks below. A later extraction or editorial pass can still reject it. Coverage is skewed toward games that already have both Wikidata entries and English encyclopedia articles. A gap is a limitation of this route to evidence. It says nothing about the quality of that game.

Store review count shows the extent of this skew. The collector found passages for 2 of 2,741 games with fewer than 25 reviews, 32 of 2,939 with 25–249, 113 of 1,288 with 250–2,499, and 119 of 332 with at least 2,500. Review counts are the aggregate values at catalog capture. The counts give no evidence that a popular mechanic caused a game's popularity.

## Why a shared identifier can be wrong

Both [Steam app 705020](https://store.steampowered.com/app/705020/Bottom_of_the_9th/) and [this Wikipedia revision](https://en.wikipedia.org/w/index.php?oldid=1358612929) use the title *Bottom of the 9th*. The Wikidata and reverse links agree. Reading the source first exposed a mismatch. Handelabra's Steam listing describes a tabletop adaptation played with dice and cards. The article covers a Konami game from 1996. This app was held before final attribution.

A second pass checked all 328 candidate matches against fresh basic Steam metadata. The [public context record](../../eval/v04/wiki/context.jsonl) stores only identifiers, hashes, decisions and brief explanations. Ten serial calls to the [Steam Web API](https://partner.steamgames.com/doc/webapi_overview) used the same [store metadata method](https://github.com/SteamTracking/Protobufs/blob/master/webui/service_storebrowse.proto) as [catalog discovery](casual-discovery.md). Of these cases, 221 matched a normalized developer name in the article and 45 more were retained after a separate check of naming, credited publishers, release dates and distinctive gameplay context. That check was performed by a coding assistant. Matching developer names alone cannot guarantee edition parity.

Five additional cases were held because the passage did not reliably distinguish the older game from a port or remaster. They were Steam apps 3014860, 3077020, 227380, 833140 and 1090920. A further 48 lacked a qualifying gameplay section and eight had too little eligible prose. Before those 328 checks, 1,905 games lacked a direct ID match, 5,036 lacked an English sitelink, nine had ambiguous app links and 22 had title or edition discrepancies.

## How each app is checked

1. Query [Wikidata](https://www.mediawiki.org/wiki/Wikidata_Query_Service/User_Manual) with batches of up to 120 Steam app IDs. Match the exact [P1733](https://www.wikidata.org/wiki/Property:P1733) value, retain its English Wikipedia sitelink and record the [item revision](https://www.mediawiki.org/wiki/Wikibase/Indexing/RDF_Dump_Format#Entity_representation). The direct property selects the best non-deprecated rank. An ambiguous app or a shared item is held. An absent match can reflect index lag or missing links.
2. Compare the Steam and Wikipedia titles after removing presentation differences and video-game disambiguators. Preserve edition numbers and plus signs. An explicit reviewed alias must match all four fields of the app, item, Steam title and article title. A similar name alone never qualifies.
3. Request up to 25 article headers together. Require the article namespace, an exact reverse Wikidata link and a non-disambiguation page. Use the [last revision](https://www.mediawiki.org/wiki/API:Revisions) at or before 2026-12-15 00:00 UTC. If the current page is newer, step back from that deadline. Identity metadata describes the lookup time and can be newer.
4. [Parse the old revision](https://www.mediawiki.org/wiki/API:Parsing_wikitext) and check the returned revision, page ID and title again. Take English gameplay sections and clearly named rule sections. A small set of individually reviewed exceptions ties a specific heading to a specific revision. Wildfrost, for instance, describes the loop under *Overview*. A later revision needs a fresh check.
5. Keep complete paragraphs with potential mechanics language. Exclude unrelated headings, tables, lists, navigation, references, media, marked quotations and paragraphs flagged for missing citations. Normalize Unicode to NFC, fold whitespace within each paragraph and join paragraphs with two line breaks. Require at least 140 characters in total and stop before a paragraph would bring the passage over 3,200 characters. The text remains untrusted evidence. A vocabulary match does not validate an assertion.
6. Check the Steam context decision against the app, article revision, Wikidata item and the digest of the article's developer credit. An unknown match or changed developer field waits for a new assessment. A matching page does not date the game build.
7. Bind the UTF-8 byte count and SHA-256 to [public attribution](../../eval/v04/wiki/references.jsonl). Keep the actual import and HTTP responses in the ignored local cache. The application ledger has one terminal outcome per app. A failed, incomplete or rate-limited request stops the acquisition after bounded retries. It cannot be counted as an absent article.

## Source-first evaluation

[The registration](../../eval/v04/wiki/audit-plan.json) was written before inspecting model proposals. The eight pilot AppIDs were excluded. A fixed SHA-256 ordering selected seven retained articles per discovery group. The assessor recorded a rule, a scope limit and the digest of a supporting paragraph for all 42 titles, then [sealed the cards](../../eval/v04/wiki/source-seal.json). [These source cards](../../eval/v04/wiki/source-cards.jsonl) are independently worded CC BY-SA 4.0 adaptations with per-row attributions. They have no role in inference or retrieval.

This protocol evaluates binding, support, scope, inference and design utility on every proposed rule for each sampled title. Another mechanic appearing in the same article can qualify. A title with no proposal is counted separately. The assistant's judgments support a technical audit. This sample supplies neither human ground truth nor a population precision estimate. Seven of the eight eligible idle titles enter the sample, compared with seven of 121 puzzle titles.

### Results before editorial decisions

The frozen input contained 495 proposals across 208 titles. In the preselected sample, 38 titles contributed 87 proposals. **Every quoted byte span resolved correctly, yet 14 proposals from 13 titles were held.** The assessor accepted 73. Four titles had no proposal at this stage, namely *Roguebook*, *D-topia*, *Assemble with Care* and *Pix the Cat*. A missing proposal contributes to coverage only. It receives no pass or hold.

| Group | Titles sampled | With proposals | With a hold | Rules checked | Passed | Held |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Roguelike deckbuilding | 7 | 6 | 1 | 15 | 14 | 1 |
| Puzzle | 7 | 5 | 5 | 14 | 9 | 5 |
| Management | 7 | 7 | 3 | 17 | 13 | 4 |
| Idle | 7 | 7 | 2 | 21 | 19 | 2 |
| Arcade | 7 | 6 | 0 | 8 | 8 | 0 |
| Tabletop | 7 | 7 | 2 | 12 | 10 | 2 |
| Total | 42 | 38 | 13 | 87 | 73 | 14 |

Ten holds concerned scope. A *Cooking Simulator* proposal lost its Career-mode qualifier when a shelf fee was separated from the preceding sentence. Two proposals had insufficient support. In *Fights in Tight Spaces* an ambiguous clause about card choices became a claim about how the action-point budget was set. Two more held proposals named an activity without a testable condition or consequence. No hold involved a broken byte binding.

[The per-proposal decisions](../../eval/v04/wiki/validation.tsv) identify the source, span and statement by digest. Each decision carries its own diagnostic. The accompanying [summary](../../eval/v04/wiki/validation.json) binds those decisions to the full proposal file and the sealed article sample. Consult the corresponding row in [the attribution manifest](../../eval/v04/wiki/references.jsonl) for the license, revision, contributors and changes. The checks measure the faithfulness and potential utility of an extraction. They cannot establish that the article itself is correct about a shipped build.

### Released rules

The [rule pipeline](../../scripts/studio/field/wiki_rules.py) excluded all 14 held proposals before publication. The [final audit](../../eval/v04/wiki/audit.json) records **481 retained rules from 206 titles**, including 73 rules across 36 of the 42 titles in the independent sample. The other 408 retained rules were outside that sample. They passed the automated pipeline without independent assessment here. The [decision receipts](../../eval/v04/wiki/verification.jsonl) connect each reviewed decision to its exact statement and span digests. They also record two truncated model responses. A request count alone cannot establish coverage or successful extraction.

## Reproduction

Run the offline checks from the repository root with the project environment active.

```sh
python -m scripts.studio.wiki --verify
python -m scripts.studio.wiki_validation --verify
python -m scripts.studio.wiki_assessment --verify
pytest -q tests/studio/test_wiki.py
```

The public [assessment verifier](../../scripts/studio/wiki_assessment.py) checks the sampling frame, receipt hashes, rule identities, byte bounds and decision counts. With the original private import and frozen proposal file available, `python -m scripts.studio.wiki_assessment --verify --rules .cache/v04/wiki-auto/rules.jsonl` also checks the original source bytes, statement hashes and the completeness of the selected rules. Both paths are offline. The original predictions and article text remain outside the repository.

To check the separate [store-context receipts](../../scripts/studio/wiki_context.py), run `python -m scripts.studio.wiki_context` with the private capture available. Add `--live` to request missing basic Steam records in groups of 35, with a maximum of 12 requests per run. A changed name, developer, publisher, date or short description requires review. Use an empty private directory for a fresh comparison.

To reconstruct only the pinned accepted passages, use the following command. Omit `--live` when all receipts already exist in the private cache.

```sh
python -m scripts.studio.wiki --replay --live
```

Replay keeps the original attribution metadata, including the original fetch date. It checks the section, byte length and digest again before replacing `.cache/v04/wiki/import.jsonl`. MediaWiki templates can change the rendering of historical articles, and an old revision may become unavailable. A discrepancy stops replay. A fresh run of discovery is a separate operation because the Wikidata index, page properties and sitelinks can change.

```sh
python -m scripts.studio.wiki --live \
  --private .cache/v04/wiki-refresh \
  --public .cache/v04/wiki-refresh/metadata
```

To reproduce the actual approvals from cached requests, run `python -m scripts.studio.wiki --review-context` and compare the private `context-proposed.jsonl` with [the checked decisions](../../eval/v04/wiki/context.jsonl). The draft recomputes the app, developer and store digests and applies recorded decisions only to unchanged inputs. This reproduced the 328-row ledger byte for byte. Re-run with `--live` in a new private directory for a discovery refresh. Inspect changed entries against the store and the article. The collector keeps unresolved cases out of the import and never overwrites the public identity decisions.

Requests are serial. The collector identifies the project and contact URL, waits 1.25 seconds between responses and the next request, caches successful responses and sets `maxlag=5` on the Action API. It respects `Retry-After` and backs off when Wikimedia reports load. Follow [MediaWiki API etiquette](https://www.mediawiki.org/wiki/API:Etiquette) and the [Wikimedia Foundation API usage guidelines](https://foundation.wikimedia.org/wiki/Policy:Wikimedia_Foundation_API_Usage_Guidelines). Run one acquisition at a time. Interrupted runs reuse successful responses.

## Reuse and attribution

**Wikipedia-derived FunAtlas paraphrases are separate [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) content.** The software license covers the code. It does not relicense Wikipedia text or its adaptations. FunAtlas selects, normalizes and paraphrases gameplay prose. For each adapted passage keep the contributor credit, article revision link, history link, change notice and license link from the matching attribution record. Indicate additional changes and share adaptations under the same license. See [Wikimedia Terms of Use, section 7](https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use#7._Licensing_of_Content).

Imported material can require extra credit. The collector holds pages with certain visible import notices for review. Automated screening cannot determine every right or detect every third-party quotation. Review the linked original and its notices when redistributing. Images, audio, screenshots and other media are outside this import. [Wikidata structured data](https://www.wikidata.org/wiki/Wikidata:Data_access) is available under CC0.

[The identity and acquisition code](../../scripts/studio/wiki.py), [section extraction](../../scripts/studio/wiki_sections.py), [network policy](../../scripts/studio/wiki_api.py) and [public validation model](../../src/funatlas/studio/wiki.py) can each be inspected independently.
