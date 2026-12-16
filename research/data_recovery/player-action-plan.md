# How often do we lose a player's actual action?

In the first 82 of 85 priority blocks of the coverage study, only
23 of 41,984 passages produced a valid draft labeled `played`.
This exploratory observation motivates a diagnostic of the original
passages. The analysis is a retrospective test of what was missed.
It cannot qualify an extraction method or release a record.

## Selection before reading any new labels

Freeze the complete [coverage frame](expansion/coverage.json).
Compare its entire priority group with the unused, retained portion
of the fresh and extension pools in the same wave. Exclude historical
recovery from the retained portion. Exclude study, calibration and
previous trial material and **all** main priority and control documents
from the retained portion. Retained passages have a Decision screen.
They were outside this wave's Flash extraction. Freeze the two sets
of document hashes and verify passage receipts for every drawn item.
The two populations differ in pool composition and prior ranking.

For each population, use three exclusive strata ordered by decreasing
lexical specificity.

1. A first-person cue from the current pipeline plus a time, condition,
   contrast or reason marker in that passage, in English or Simplified
   Chinese. A marker anywhere suffices.
2. A first-person cue without a marker.
3. The remaining passages, including implicit or omitted speakers.

For each of the six cells, take 72 passages by ascending SHA-256 of
the salt in the selection code and the review document hash. Shuffle
by a separate salt and deal into two equal packets. This oversamples
small strata. Report counts separately and weight by each stratum's
population for within-frame estimates. A lexical cue cannot establish
a player's behavior or a causal effect.

## Two independent source readings

Two isolated bilingual AI readers per packet see only an opaque ID and
the original passage. They do not see game identity metadata, strata,
proposals, scores, ranks, or prior labels. They separately mark three
binary fields, with one short private reason.

* **Action.** The author explicitly describes an action they actually
  took in gameplay. Concrete retry, changed tactic or decision to stop
  a particular play activity qualifies. Exclude advice, capabilities,
  hypothetical behavior, buying the game, generic playtime, wishes and
  feelings alone.
* **Linked action.** The passage explicitly connects such an action
  to a specific game event, choice, constraint or mechanic. A mere
  list or ordering of events is insufficient. A link requires an action.
* **Feeling.** The writer states their own evaluation or feeling about a
  specific interaction. Generic approval and inferred motivation fail.
  This can be present with or without an action.

The primary measure is the count of jointly recognized linked actions
in each cell. Also report total action and feeling agreement, split
votes and the overlap with valid `played` proposals. A matching mode
does not prove that the action is the same. For each jointly recognized
linked action in the priority group keep its original draft mode or
failure and the original machine decision before the extra scope check.
Source readings are descriptive AI judgments without human adjudication.
No direct inference about the prevalence of player behavior, enjoyment
or causality is warranted.

Reserve all 432 documents from any later study targeting player
behavior. Keep all primary production routes, outcomes and eligibility
unchanged. No new provider call, admission or serving change is allowed
by this diagnostic.
