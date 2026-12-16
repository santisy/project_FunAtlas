# How a review becomes evidence for a game maker

A designer asks whether to reveal the cost of a failed move. A review
may describe a cost. A developer may report adding a preview. Neither
source tells us how many people understood it. A useful answer identifies
the missing observation and proposes a way to collect it in the maker's
own build.

## Keep the claims separate

| Question for the maker | What can support an answer | What still needs a test |
| --- | --- | --- |
| What does the game allow? | A rule description with a condition and an effect, attributed to its source and version where available | Whether the same action is legal in this build |
| What did a player do next? | An explicit account of the author's action, or a recorded sequence of inputs | How often that choice occurs or why they made it |
| How did it feel? | A person's explicit description of their reaction to that interaction | How others feel or whether the interaction caused it |
| What changed? | A dated announcement naming an implemented change | The old value when absent, the current value and the effect on play |
| What should I change? | The maker's goals and constraints, relevant observations and a competing explanation | A discriminating comparison with an observable outcome |

This distinction draws on the separation of mechanics, dynamics and
aesthetics in [Hunicke, LeBlanc and Zubek](https://users.cs.northwestern.edu/~hunicke/pubs/MDA.pdf).
The table describes our evidence policy. It does not assign a single
emotion to a mechanism. [Lin and colleagues](https://sailresearch.github.io/sail-website/data/pdfs/EMSE2018_AnEmpiricalStudyOfGameReviewsOnTheSteamPlatform.pdf)
found actionable information in both positive and negative Steam
reviews. A recommendation or star rating cannot substitute for the
sentence describing what happened.

## Count at the right level

1. **Capture.** Keep a fixed cutoff and separate game, language, page,
   review and passage. Track repeated IDs and repeated text within each
   game. Keep edits visible in the [capture accounting](data/capture-depth-method.md).
   The number of candidate passages can exceed the number of reviews.
2. **Choose what to read.** The [coverage draw](data/coverage-draw.md)
   rotates through games. It prioritizes breadth and leaves many reviews
   unread. A [passage screen](data/decision-screen.md) steers expensive
   reading. A separate [low-score study](data/low-score.md) checks
   useful material the screen could miss. In its two groups, both readers
   saw useful material in 2/80 and 26/80 passages. Those groups have
   different selection rules.
3. **Write one attributable observation.** DeepSeek Flash reads the local
   passage. It must preserve who acted, what was possible, what happened,
   and any essential qualification. Private source anchors allow an
   operator to check the text. A new reading can veto an unsupported
   claim, a mistaken field or an unclear referent.
4. **Challenge the method.** Mask verdicts and mix approved and withheld
   proposals. Two isolated AI readers vote independently on support,
   practical usefulness and fields. Measure their agreement, report
   disagreements and keep the two populations separate. Readers can
   share model biases. These are AI audits. Human validation is still
   needed.
5. **Publish a version.** A batch needs to meet its registered thresholds
   for unsampled records to qualify. Disputed records stay out. Where
   batch qualification fails, only individually endorsed observations
   can enter under a registered direct review. The [coverage table](overview.md)
   counts searchable observations and shows how many were checked
   individually. The [installation guide](snapshot.md) identifies the
   exact snapshot used by an agent.

## Why keep the first classifier?

In a [matched 1,080-passage study](data/production-cost.md), Flash alone
produced 64 fully endorsed observations. Putting Gemini Decision 2
before the writer produced 63 with 605 writer requests. Requiring a
second Decision score after drafting lowered that to 33. Cheap requests
can be costly per supported observation.

In a [separate confirmation](data/index-ablation.md), removing the
second score added 224 candidates on 4,096 priority passages. The two
readers jointly endorsed 173 of 200 sampled additions on all dimensions.
That result motivates [a new procedure for later populations](../../research/data_recovery/screen-path-plan.md).
The existing decisions remain frozen. The first screen, writer, source
checks and independent release audit still apply.

## Preserve detail without inventing a story

[Review mining for playability](https://www.mdpi.com/2078-2489/12/3/129)
illustrates how categories and sentiment can summarize a game. For a
maker changing one interaction, a topic alone leaves the condition,
speaker and consequence unspecified. Inspired by [question–answer
semantic role labeling](https://aclanthology.org/D15-1076/) and [structured
sentiment analysis](https://aclanthology.org/2022.semeval-1.180/), our
[interaction study](../../research/data_recovery/interactions-plan.md)
tests whether two precise highlights retain the relation in a note.
We check the relation against the original passage and distinguish a
system response, an actual player action and an expressed feeling.
It is valid to leave a field empty.

A [source audit](data/player-actions.md) exposed a gap between describing
a mechanic and reporting what a player did. We tested a
[dedicated writer](data/episode-trial.md) and [two revisions](data/action-comparison.md)
on the same 384 passages. None met the admission thresholds.
The [format experiment](data/format-recovery.md) tracks incomplete
responses separately from unsupported claims.

Changing the passage can also change the evidence. In a
[comparison of two passages per review](data/window-study.md) the alternative
with an action word and connective added 16 accounts of something the
author did. Only three of those reviews gained an explicit response to a
gameplay constraint in that passage. The other sampling rule gained one
response. Neither met the prespecified threshold for further extraction.
The [first-person reading](data/personal-actions.md) and
[gameplay response check](data/response-review.md) apply to separate material.

[Research on video game fixes](https://stairs.ics.uci.edu/papers/2021/Well_Fix_It_in_Post_What_Do_Bug_Fixes_in_Video_Game_Update_Notes_Tell_Us.pdf)
shows why historical changes deserve separate treatment. Our [change
records](data/news-changes.md) use the announcement date. An update can
describe a previous build or a fix that later regresses. Finding a
similar complaint in a review cannot establish that it triggered the fix.

## What can be checked independently?

The public release contains aggregate counts, masked grades, checksums
and attributed summaries. The [operator guide](data/operations.md)
covers private replay, request accounting and the shared Decision limit.
Rerunning from public records verifies arithmetic and integrity. Checking
a paraphrase against the exact source capture also needs permission to
access that capture. Money spent, records accepted and better answers
to makers are three separate measurements.
