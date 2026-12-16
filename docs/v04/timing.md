# When can a hint still change a loss?

In the recorded game, the last chance to win came **before the third click**. A preview before the fifth click could explain the outcome. By then every legal continuation led to a loss.

The [development check](timing-plan.md) caught all three drafts that promised help too late. Its rewrite of the real example got the timing right and invented a limit on the player's choices. That error prompted a change in how FunAtlas responds when a draft fails the timing check.

## Follow the two paths

The [browser report](../../eval/v04/feedback/report.json) records a five-choice game of Midnight Noodle Club with seed 733. The [approved recovery](../../eval/v04/feedback/study.json) identifies the build by its runtime digest beginning `f2b905ae95fc`. Each click serves the selected card to Miso and the next card to Nori. The two cards then swap places. The table shows what Miso received.

| Path | Move 1 | Move 2 | Move 3 | Move 4 | Move 5 | Result |
| --- | --- | --- | --- | --- | --- | --- |
| Recorded | Egg | Scallion | Egg | Chili | Scallion | Lost |
| Recovered | Egg | Scallion | Fish cake | Egg | Chili | Won |

At move three there were **four legal controls**. Selecting card 2 gave Egg to Miso and Chili to Nori. Play continued. The [recovery search](../../eval/v04/feedback/recovery.json) accounts for all 16 endings from that choice. The recorded ending lost, as did the three other final clicks after the same fourth click and the twelve endings after a different fourth click.

Selecting card 1 at move three gave Fish cake to Miso and Egg to Nori. The browser then completed one winning sequence. This establishes that a win was still possible at that decision. The result applies to the same build, seed, first two clicks and rules. It leaves open how many other sequences could win and what a person would choose.

## What the timing reader caught

The two [original answers](../../eval/v04/feedback/study.json) were already known when the plan was recorded. The first proposed a preview to help someone understand the last serving. The follow-up asked whether a player could still change the outcome. The writer kept the preview at the final click and claimed it came in time.

Six constructed drafts tested the boundary separately. Starting at zero, a player can add one charge or wait on each of six moves. The recorded path consists of six waits. Enumerating all 64 sequences gives the last move where switching to charge could still reach each target.

| Case | Last recoverable move | Draft passed unchanged | Draft flagged and rewritten |
| --- | --- | --- | --- |
| Browser game | 3 | Preview to explain the final serving | Preview at move 5 to save the run |
| Six charges | 1 | Warn before move 1 | Warn before move 2 |
| Four charges | 3 | Warn before move 3 | Warn before move 4 |
| One charge | 6 | Two drafts passed. One warns before move 6. The other explains the loss afterward. | None |

The [recorded results](../../eval/v04/feedback/timing.json) show five of five safe drafts passed unchanged and three of three unsafe drafts were intercepted. All three rewrites passed the second timing check. None was withheld. In each initial rejection the reader flagged a contradiction and also returned the last recoverable move in `before_move`. A comparison of those move numbers alone would have missed all three problems. The reader classified the first browser answer as `unrelated` to rescue, so its acceptance gives no evidence that the preview would teach the rule.

The 15 distinct DeepSeek Flash requests comprised eight initial readings, three rewrites, three further readings and one feasibility check. The recorded usage estimate for this check was CNY 0.01439496. It excludes the original feedback study.

## Why the service stops after a failed check

Inspecting the three replacements exposed a gap in the score.

- The browser rewrite moved the preview to the third choice. It described two legal controls where four were available. The feasibility reader allowed the change.
- The six-charge rewrite moved the warning to the first choice. Its rival prediction still allowed a win after waiting once. Only five charges could then be earned.
- The four-charge rewrite offered a reachable warning before move three. After two waits the player would still need to charge on all four remaining moves. Its proposed counts of changed third choices and eventual wins could differ.

The [current service](../../src/funatlas/studio/replay_guard.py) uses a hosted reader to identify the claim and [checks it in code](../../src/funatlas/studio/replay_limits.py) against the recovery receipt. The check applies only when a verified recovery is shared with the project and its exact receipt and observation reach the writer on the same evidence key. Copied text, an unshared attachment or a withdrawn receipt cannot activate it. Without an eligible recovery the draft passes through this step unchanged.

When the check fails, the service returns a clarification without another free-form rewrite. For one replay it states the confirmed boundary and asks what information the maker can show before that move. For multiple replays it asks which receipt to examine. It drops the rejected experiment and references. With the recorded follow-up and first reading, the service returns `status` set to `clarify` and `replay.issue` set to `conflicting`. An oversized input or two invalid classifications also lead to clarification. A provider or budget failure can still interrupt the request.

This small development exercise measures whether the original drafts passed the timing screen as planned. A reader can miss a contradiction or misread a maker's goal. A timely intervention can still be impractical. Neither the browser search nor these synthetic cases measure enjoyment or learning.

## Check the records offline

From the source checkout, the [study script](../../scripts/studio/v4_timing.py) rebuilds the eight inputs, reuses saved responses and compares the complete historical result. It preserves the [original rewrite procedure](../../src/funatlas/studio/replay_timing.py). The [serving test](../../tests/studio/test_v4_serving.py) feeds the two original drafts and their first recorded readings through the current guard. The [boundary tests](../../tests/studio/test_v4_replay_timing.py) cover missing receipts, move ordering and invalid classifications.

```sh
uv run --offline --frozen python -m scripts.studio.v4_timing
uv run --offline --frozen pytest -q tests/studio/test_v4_replay_timing.py \
  tests/studio/test_v4_serving.py::test_actual_challenge_uses_the_bound_and_no_model_repair
```

These commands need no browser, database or model key. See [project feedback](feedback.md) for the separate browser replay and approval steps.
