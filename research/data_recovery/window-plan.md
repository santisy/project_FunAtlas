# Can a second passage recover a gameplay decision?

A short passage may be excellent evidence about a rule and omit the author's
choice elsewhere in the same review. The [first-person study](personal-plan.md)
could not see those other sentences. This is a source experiment. No new
passage can enter the public edition through this study.

## Fixed sample

Use the coverage range only. Under the original personal study's exclusion
rules, 10,585 unused retained documents have no first-person marker in the
selected passage. An offline feasibility count before registration found
3,184 with a non-overlapping window passing basic text safety checks, 1,381
with a first-person alternative. Of these, 451 also matched a broad action
vocabulary and 295 matched a connective in the same passage as well.
These are lexical counts. No new source labels were inspected.

1. Recreate the original retained population. Exclude all historical recovery,
   development material, earlier trials, the 432 source diagnostic documents,
   all primary draws including controls and all first-person study documents.
   Do not inspect primary model outcomes when selecting.
2. Require a second window from the sealed index of unchanged reviews. Its
   UTF-8 byte range may not overlap the selected span. Require a first-person
   marker. Check the source safety rules. Exclude exact or normalized matches
   to the original inventories, calibration passages, additional historical
   queue and [prior alternate draw](alternate-plan.md), and repeated selected
   windows. Never assume a passage was not written by another player merely
   because its text is unique.
3. Stratify by whether a document has a qualifying second passage with both
   a connective and a possible action word in the [fixed bilingual list](window_draw.py).
   Choose one such passage if possible, otherwise one of the remaining
   qualifying first-person passages. Break ties by salted SHA-256 order.
   Take 120 documents per stratum by a separate hash order. Verify the first
   screening receipt, both original byte bindings, date, app, language and
   source metadata before showing either passage to a reader.
4. Blind the 480 windows with new IDs. Randomize the side assigned to the
   first packet separately per document, balancing within each stratum.
   Send the other side to a disjoint pair of readers. Shuffle separately
   before distribution. No reader sees both windows of a document.
   Seal the sample and code before opening the first grades.

## Evaluation

Use the [source rubric](rubrics/window.md) for all four isolated AI readers.
Primary endpoint per passage is a concrete response to a gameplay constraint
explicitly reported by its author and independently recognized by both readers.
Secondary endpoint is a specific first-person gameplay action. Preserve
disagreements. Neither an event count nor an endorsement is an estimate of
player prevalence. A lexical cue can be quoted speech or a generic opinion.

Report separately per stratum how often both passages pass, only the original
passes, only the second passes or neither passes. Show agreement for each
side, language composition and the number of games represented. Report a
descriptive two-sided exact sign test on discordant documents, with the
usual independence caveat for repeated games and related readers.
The two strata have different inclusion rates. Do not treat their pooled
fraction as a population estimate or infer that adding a particular word
caused a difference.

For a stratum with at least ten additional jointly supported responses and
more gains than losses, test the frozen personal reader on an independent
range before considering a new publication route. Otherwise retain the
negative result and spend no provider calls on these alternate passages.
Never promote a diagnostic document or change an earlier grade.
