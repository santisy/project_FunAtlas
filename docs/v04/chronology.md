# Connecting reviews to announced changes

Methods recorded on 2026-12-15 at 16:23 UTC, before running semantic matching. A [five-pair pilot](../../eval/v04/field/chronology-pilot.tsv) used term overlap to check the feasibility of linking the two channels. The pilot may appear in the main collection if it independently passes the same checks. It is excluded from both subsequent precision assessments and the fresh retrieval exercise.

## Research question

When a game maker asks about a specific obstacle, can we locate both a player account and a documented design intervention on the same operation? [Lu and colleagues](https://dl.digra.org/index.php/dl/article/download/1303/1303/1300) studied changes in topics in Steam reviews across releases. [Work on update notes](https://stairs.ics.uci.edu/papers/2021/Well_Fix_It_in_Post_What_Do_Bug_Fixes_in_Video_Game_Update_Notes_Tell_Us.pdf) treats fixes as evidence in their own right. Our unit is a pair of specific, individually sourced observations. This index supports inspecting decisions in context. Sampling, changing builds and the absence of exposure data preclude an effect estimate.

## Eligibility and screening

1. Use the released Steam observations from this edition. Exclude legacy records, forum posts and article summaries. Within one application, consider every combination of an announcement and an unedited review with different UTC publication dates at most 365 days apart. Edits make the order of the quoted claim ambiguous. Steam does not provide the complete revision history of announcements.
2. Order by application and opaque evidence keys. Present one change at a time with up to ten eligible review statements. Withhold structured dates, time order, vote, game title and ranks. A model may still infer timing from the writing. Request only a shared operation or a specific common obstacle. Exclude category overlap, incidental mentions and hypotheses about development intent.
3. In a separate request, challenge each proposed link against both original excerpts and both statements. Require the same relation type and exact, nontrivial anchors from the correct passages. Publish hashes of the anchors, request and response metadata, and the independent disposition. Keep source text and raw model output private. Invalid responses cannot create a link.
4. Present each confirmed proposal to an assistant for an editorial decision without structured dates. Require the label to fit both accounts. A shared operation must identify the same controllable action, rule or state change. A related obstacle must identify the same observable symptom at the same step, even if its cause is uncertain. Reject broad or ambiguous pairings, mismatched conditions, or unsupported labels. Record one decision per confirmed pair. This is an assistant review, with no human labels.
5. Among retained links, sort by absolute time gap and then the two evidence keys. Use each review and each change at most once. Report the number eligible, proposed, independently supported, rejected by editorial review, skipped for reused records and published. Break out the final order in both directions and the two relation types. No ranking by sentiment, popularity or a preferred direction of time.

A publication can describe an earlier session or a future deployment. A developer's note cannot tell us that a reviewer saw the new build. A later complaint cannot establish that the intervention failed. A review written before an announcement cannot establish that the developer saw it. Ask what would need to be measured in the current prototype.

## Request construction incident

At 21:57 UTC the first run stopped with HTTP 400 and an empty results file. Ten initial match requests had no usage return. The prompt specified an object example but omitted the word JSON required by the [DeepSeek output mode](https://api-docs.deepseek.com/guides/json_mode/). At 21:58 UTC we inserted that word in the output instruction and restarted the eligible batches. The matching criteria, sample, verification and editorial policy stayed fixed. The [regression test](../../tests/studio/test_v4_chronology.py) now checks both instructions independently of any words supplied by a player. These failed requests have unknown billing and are excluded from the completed-response estimate.

## What survived

The [627 batches](../../eval/v04/field/chronology.jsonl) covered 2,994 eligible combinations. The matcher proposed 12. A second request rejected 11 and supported one. The sole survivor passed the editorial check. No accepted pairs were lost to record reuse. All 639 completed calls together cost an estimated CNY 0.17.

* On December 8, 2026, a player described a mismatch between the mouse position and stones in a news puzzle.
* On December 14, the developer reported correcting both the preview and placement of stones under the pointer in the Bunbunmaru Newspaper puzzle.

Both records concern the same operation. The [two keys](../../src/funatlas/data/field/timeline.jsonl) let a maker inspect the dates and provenance separately. A useful follow-up in a new build would compare the pointer, preview and final placement under different zoom levels. We do not know whether the developer saw this report or whether the original player experienced the fix.

One retained connection gives little evidence about recall. In particular, a missing link gives no reason to conclude that a studio ignored its players.
