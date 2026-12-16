# Does a discovery label identify a playable loop?

Registered at 2026-12-15 16:54 UTC. Scope is the English Steam listing attached to each original catalog hash. No classifications or assessment inputs have been generated. The store discovery filters, titles and depth selections are fixed. This is a separate catalog diagnostic and will not change retrieval, title membership or evidence admission.

## Question

When a maker asks for an example of a mechanic, a product label alone can mislead. A game with a card collection might use fixed pre-match decks. A management game might allow direct service without running a business. Determine how often the description explains the corresponding loop. Passing is evidence of what a publisher describes. It does not certify the game's current rules, quality or suitability for a given player.

## Method

Check each English full description (short fallback) after the original normalization. Withhold changed or missing digests, empty text and text over 9,000 characters from inference. Mark these unavailable with the specific reason. Assign each game the already published primary discovery group. Send only its group definition and normalized description to one hosted Flash call without names, tags, play evidence, ranks or review counts as extra fields. Names may appear inside descriptions. Retain UTF-8 byte positions of two supporting phrases for a clear decision, one for partial and none for unclear. Require exact contiguous matches in the description. Fail unparseable output or missing quotes closed and report its frequency. Reuse identical request receipts.

- **Clear** requires the two concrete elements below and evidence that they feature in play. They may occur in a single sentence. A genre name by itself proves neither.
- **Partial** requires one concrete element or a closely related playable mechanism. Use this if the second condition is only implied. For example, assembling an equipment loadout between missions can be related without demonstrating the deckbuilding loop.
- **Unclear** covers unrelated descriptions, pure labels, marketing or insufficient information. Never infer rules from another game or a familiar name.

| Group | First element | Second element |
| --- | --- | --- |
| Deckbuilder | A deck or recurring pool of drawn playable cards changes through acquiring, selecting, replacing or removing cards. | The description situates that change within a run of encounters or a resettable attempt. Building a fixed deck before a match, drafting gear or rolling dice alone is insufficient. |
| Puzzle | A player manipulates, selects or deduces something identifiable. | A stated constraint, pattern or target determines a solution. A generic promise of puzzles is insufficient. |
| Management | The player runs a service, business or organized operation. | The player directs concrete orders, production, scheduling, stock, staffing or spending in it. Just furnishing a space is insufficient. |
| Idle | A recurring resource, counter or other progress accumulates by repetition or automatically. | It funds or unlocks upgrades, automation, resets or another lasting increase in productive capacity. Offline earnings are optional. |
| Arcade | The player repeatedly acts on an identifiable control task. | Timing, precision, dodging, rhythm or fast reactions determine success. Points on their own are insufficient. |
| Tabletop | The player uses identifiable cards, tiles, dice, pieces or a board. | A turn, hand, move or placement rule constrains their use. A tabletop theme or equipment icon alone is insufficient. |

## Independent check

Before any predictions, select 60 deckbuilder games by ascending lowercase SHA-256 of UTF-8 `funatlas-loop-check-1/sample/` plus the decimal AppID. Select ten each from the depth and light groups of each of the five additional genres the same way. Break ties by AppID. Use the joint ascending order of SHA-256 with prefix `funatlas-loop-check-1/order/` for assessment. Preserve all 160 positions without replacement. A separate coding assistant sees the definition, primary group and normalized description without the hosted decision or the depth, rank and review metadata. It records one English reason per judgment. Missing sources stay in the sample. No human labels.

Compare the three-way decisions and binary clear decisions on assessable records. Report the full matrix, numerator, denominator, coverage and failures by group. Include a tag-only baseline that accepts every listing. In the original deckbuilder sample, also compare the simple extra card-tag heuristic already in the catalog. Use per-group results. Pooling over these unequal selection probabilities cannot estimate catalog-wide accuracy. Never reclassify the sample or tune the prompt on the decisions. A high share of partial entries may reflect a terse listing, an adjacent mechanism, a loose discovery tag or an overly strict rubric.

Privacy detail, 16:55 UTC before selection. Mask obvious contact handles, email addresses and phone numbers with spaces of the same character length before either inspection. Give the hosted model plain description text as the data message. Require that each supporting phrase also matches the original, unmasked description. For repeated phrases use the first matching occurrence.
