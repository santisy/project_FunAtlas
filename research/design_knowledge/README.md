# What the summaries missed

**FunAtlas · design knowledge pilot · 17 December 2026**

A maker balancing a combo needs to know when it becomes playable. FunAtlas kept the price of The Uniter in *Wyldernook* going from five to six resources. The [developer's announcement](https://store.steampowered.com/news/app/1622400/view/1843481262704956) also says that extra copies were easier to produce. The intended delay was one turn. Neither the card's price nor the [published explanation](https://steamdb.info/patchnotes/25259702/) establishes how the change affected actual games. These are two locators for the same announcement.

That distinction changes the question a maker can ask. **At what point does a price change actually cost the player a turn?** A discount, burst of income or free copy could erase the delay. That is an inference to test in the target game.

This directory holds a single-reader audit, an export of attributed evidence and six worked design examples. All sit beside the frozen [v0.5 edition](../../docs/v05/overview.md). The pilot made no paid API calls and left public search, production settings, training data and the [804-request evaluation](../../docs/v05/engine-decision.md) untouched.

## How much information can be joined?

The [replayable census](counts.json) covers 20,114 records in 5,155 of 7,300 catalog titles. Of the 4,584 games with player evidence, 949 also have an announcement. Of those 949, only 429 have an announcement and player statement with an overlapping broad topic. 184 of the 4,584 games have a Wikipedia rule summary. Just 63 have all three source types.

A shared game and topic do not establish the same mechanic, version or event. The bundled data has one explicit dated player–change link in its timeline. That is a count of existing annotations. The number of valid but unlinked pairs remains unknown. Only 12 of 2,346 transition records fill the optional previous-value field. The text can still state both values.

There are 16,570 player statements. Of these, 609 have both condition and response fields, including 606 Steam reviews and three discussion posts. A separate set of 560 curated highlights contains 491 game effects, 54 evaluations and 15 player actions. The two inventories overlap.

| Source stratum | Population | Read | Apparent rationale | Situated action | Conditional mechanic | Other |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Reviews with both fields | 606 | 48 | 0 | 5 | 19 | 24 |
| Remaining reviews | 15,759 | 48 | 0 | 3 | 22 | 23 |
| Discussions | 205 | 48 | 0 | 4 | 27 | 17 |
| Wikipedia | 481 | 48 | 0 | 0 | 40 | 8 |
| Announcements | 2,346 | 48 | 3 | 0 | 43 | 2 |

One AI reader categorized a deterministic sample under the [reading plan](plan.md), seeing only each statement. These [labels](readings.tsv) are provisional. The sample deliberately overrepresents several groups. A difference of two cases cannot justify a filter. Requiring both fields would discard some reported actions and retain many descriptions of system behavior. The three apparent rationales include a restriction on the Monolith later identified as a technical repair in the original announcement. This illustrates why an excerpt-only label can mislead.

## Did the source contain the missing explanation?

We matched the source document and byte-span digests for 2,345 announcement records. The local page lacked the matching document for `obelisk-patch05-b`. It was excluded from this paired check. A fixed English phrase screen found 431 leads. We read 40 leads and 20 of the remaining 1,914, using at most 280 adjacent characters on each side. Scope checks also used the title and opening of selected announcements. The 60 judgments cover 60 documents and 60 games. One record also appears in the 240-statement reading. The original [extraction instructions](../data_recovery/news_changes.py) focus on the implemented change in 7–30 words. We examined the resulting text and its source. This does not isolate a causal contribution of the prompt versus other processing stages.

| Selection | Read | Explicit reason | Kept | Partial | Omitted inside the selected passage | Omitted outside it |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Phrase matched | 40 | 9 | 2 | 1 | 3 | 3 |
| Control | 20 | 3 | 0 | 0 | 2 | 1 |
| Selected sample | 60 | 12 | 2 | 1 | 5 | 4 |

These are [individual judgments](context.tsv) on an enriched sample. **Do not extrapolate 9/12 to the corpus.** Three controls contained an explicit reason, so the screen misses useful material. Use it for ordering review only. We found evidence of two separate losses. Five reasons were present in the original selected passage but absent in the released statement. Four required nearby context, so rephrasing the selected text alone would still miss them.

| Example | Detail from the source | Consequence for the data model |
| --- | --- | --- |
| [Factory Outlet Simulator](https://store.steampowered.com/news/app/2981590/view/5963413728338526880) | Returning an item requires an empty box or one containing the same product. | Attach eligibility to the action. The next sentence provides the boundary. |
| [Saleblazers](https://store.steampowered.com/news/app/1419850/view/1796631172382131) | The team considered small bargaining gains unattractive and wanted an occasional tempting risk. | Separate the reason for a 20× ceiling from the frequency of taking the risk. |
| [Monster Train](https://store.steampowered.com/news/app/1102190/view/3942305442248876723) | A card combined draw with an energy discount. Its discount fell from two to one in a limited public test. | Bind the cost to the tested branch. Do not infer release behavior. |
| [Cook Serve Forever](https://store.steampowered.com/news/app/1928090/view/5756237364312430436) | The developer described combined preparation tasks in a prototype. | A design exploration cannot certify a shipped feature. |
| [Coffee Shop Tycoon](https://store.steampowered.com/news/app/370060/view/5679673637652836036) | The old roasting price was 350 points. A nearby rationale concerns employee progression. | Recover the prior price. Reject the rationale from the adjacent mechanic. |

Two details were added after the reading as examples of eligibility and original prices. They do not count towards the twelve reasons. The [anchors](anchors.json) bind the original byte ranges, context and scope excerpts to digests. Keep the game, date, source role, version and eligibility together. Separate what the rule does, why someone introduced it, what a player reported, what was measured, and the proposed implication. A missing outcome remains unknown. The raw archive stays private. The public replay can verify the bindings to notes and votes, but an independent reader needs the original source to judge meaning.

## How a maker can use the evidence

The [six examples](decisions.json) illustrate questions about openings, combo timing, help, undo, risk and visibility. The cases use 25 source entries. Fourteen announcement annotations are also available for direct inspection, including eight beyond the examples. There are 33 distinct evidence entries in these two views. They include [eight public references](references.json) checked during this pilot.

* For the opening hand, [Hearthstone's Quest design](https://hearthstone.blizzard.com/en-us/news/20567342) explains why guaranteed access to a single setup card can carry a cost. The [London mulligan](https://magic.wizards.com/en/news/announcements/london-mulligan-2019-06-03) documents a different tradeoff. A Flaregate Network player liked more predictable starts. A Cubic Cosmos player reported an infinite sequence with guaranteed cards. None of these establish the ideal opening for another game.
* For hints, [PlayStation Game Help](https://blog.playstation.com/2021/06/11/a-closer-look-at-ps5s-game-help-feature/) describes graded disclosure. [Wauck and Fu](https://www.sift.net/sites/default/files/publications/wauck_iui2017hints.pdf) compare delivery modes. [Lofaro et al.](https://research-repository.st-andrews.ac.uk/handle/10023/33010) describe patterns among Binairo players. These sources help distinguish availability, disclosure and measured performance. They cannot supply the particular first-person account sought in [m02](../maker_questions/briefs.tsv).
* The *Bonfire Peaks* rule and player report are separate sources from different dates. The latter describes repeated retries on collapsing paths. It does not establish which undo limit that player had. Rule text from [Wikipedia contributors, revision 1374720294](https://en.wikipedia.org/w/index.php?oldid=1374720294) was selected and paraphrased by FunAtlas under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Attribution stays on the individual entry in the export.

The examples were curated after reading sources. They are neither a serving route nor a held-out benchmark. A challenge suppresses the dependent suggestion and keeps unaffected sources available. This is a temporary view. It does not store feedback, revise the underlying statement or establish that every citation was logically necessary.

## Research basis and validation

[Claimify](https://aclanthology.org/2025.acl-long.348/) motivates checking coverage and ambiguity when extracting claims. [DnDScore](https://aclanthology.org/2025.emnlp-main.1205/) motivates verifying a narrow claim in its source context. [VERGE](https://aclanthology.org/2026.aacl-long.139/) studies whether a question actually depends on several pieces of evidence. Here removal checks verify the software's dependency policy alone. They do not replicate those papers or test an LLM's ability to reason from the sources.

For a future effectiveness test, freeze new maker questions before reading the supplementary material. Give the same maker model the same project constraints and answer budget. Randomize the original note, the context-preserving version of that note and an equally long unrelated detail from the same title. Keep unsupported or ambiguous tasks in the denominator. Have separate readers grade condition preservation, actionable differences, unjustified causal claims and the quality of proposed edits without knowing the arm. Never use these six examples as test questions. No such effectiveness test ran here.

## Offline replay

Run from the repository root with the frozen development environment. The public commands need no database, paid API or model.

```sh
python -m research.design_knowledge.audit
python -m research.design_knowledge.casebook --case timing
python -m research.design_knowledge.casebook --case timing --withhold g1622400-n4d09dae7cd9205-6ef8fabe31
python -m research.design_knowledge.report
python -m pytest -q research/design_knowledge/test_knowledge.py
```

Open `.cache/work/knowledge/FunAtlas-Design-Knowledge.html` locally. The neighboring JSON file exposes the full structure. The optional viewer check uses Node, Playwright and its installed Chromium browser.

```sh
NODE_PATH="$PWD/eval/v02/node_modules" node research/design_knowledge/verify-viewer.cjs
```

Only an operator with the exact original local archive can run `python -m research.design_knowledge.passages`. It checks the sample and all extended anchors without fetching new material. Do not publish the local work directory. The public export contains paraphrases and source locators only.
