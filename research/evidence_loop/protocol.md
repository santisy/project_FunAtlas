# FunAtlas evidence and decision study

Registered before viewing the new prompts, grading guides or responses. See the
adjacent registration for digests, date, parent revision and study ceiling.

## Why two experiments

A question written from a known passage tests lookup. A maker who has never
seen the catalogue can ask about an absent event. Measure both what reaches
the writer and what reaches the maker, following the diagnostic separation
in [RAGChecker](https://arxiv.org/abs/2408.08067) and the distinction between
correctness and citation quality in [ALCE](https://aclanthology.org/2023.emnlp-main.398/).
For advice, test whether separating the maker's rules from analogies protects
the legal change and leaves room for different predictions. Selective use of
retrieval is motivated by [Self-RAG](https://arxiv.org/abs/2310.11511).
We do not train a critic. An author model approving its own proposal provides
weak assurance, a concern also studied by [Stechly et al.](https://arxiv.org/abs/2310.12397).
None of these studies validates a game mechanic or estimates enjoyment.

## Sealed sample and information boundary

Two separate AI authors working without the library or earlier prompts each
created one English file. Six genres receive equal weight. The authors will
not grade. Files stay out of development. Only schema, counts and digests are
available to the implementation team until implementation freeze. Use the old
20 maker questions and 24 design briefs for development. Treat every result
on those old sets as exploratory. Retain the original v0.4 reports.

Freeze implementations and study choices before opening either new set to its
corresponding pipeline. Pass only the original maker text and genre as input,
plus the same standard task instruction within a design comparison. Withhold
rubrics, row IDs, stratum labels, arm labels and outcomes from generation and
search. Include every case. Freeze outputs before revealing assignments and
reading ratings. Publish departures, failures and retries with their effects.
No keeping the better of multiple draws.

## Player accounts

30 questions, five per genre. Use the same frozen reviewed edition for the
standard source path and the candidate on the fixed collection. Also evaluate
an operator search of previously captured private passages, driven only by
the question. This is a separate, open-archive condition. It has a larger
search surface and may use extra calls. Preserve a row's original source
language and the boundary between an account and the game's rules. No new
download, post-hoc question rewrite or feedback-based promotion during the test.

* Primary outcome is a complete answer supported by a cited account of the
  requested interaction, circumstances and reaction, with no material overreach.
  A request for one account needs only one. Assembling an experience across
  different players fails. A partial match must clearly mark the missing link.
* Record supported partials, no useful answer and material unsupported claims
  separately. Report how often a directly relevant account was offered and
  how often one was actually cited. Keep possible leads that failed source
  checks separate from approved evidence.
* Raters see the maker's question and the rubric, answer, and the cited text
  required for assessment. Grade source relevance separately from answer
  quality. A claim of no evidence is scoped to the records checked.

## Design

18 tasks, three per genre. Run the existing writer on the same context with
offered evidence and with an empty evidence list. Compare the new strategy
on the same input with access to the offered evidence. Permit an explicit
rule or feasibility step and optional later citation. This compares complete
strategies with different costs. Count neutral and failed turns.
Use the original [four axes](../../scripts/studio/first_turn/protocol.py).
Legal requires reachable current and proposed states and respecting every
constraint. Single requires one concrete change. Decision requires two
distinguishable predictions for a voluntary choice. Metric requires variable
behavior on comparable eligible opportunities and an explicit reversal.
Primary outcome is passing all four. Report legality separately as a safety
check. Null proposals fail every axis. Show the four public fields to readers
in the same form with arm labels removed. Check source attribution separately.

## Analysis and promotion

Assign opaque labels independently per question. Obtain independent AI
reading in new contexts with no access to assignments. Use the first
designated reader as primary. Where a second reading is available report it
separately with agreement and sensitivity. Readers may recognize writing
styles. Include per-case decisions, paired gains and losses, net differences,
and two-sided exact paired tests for primary comparisons against v0.4 with
evidence. Report uncertainty without a population or enjoyment claim.
Compare costs at the recorded token rates, allowing for cache hits. The
hard limit for all new Flash work is CNY 5, including unsettled reservations.
Record development costs separately from evaluation calls.

Any change to the ordinary serving path requires gains on the relevant new
primary outcome, no lower legal count for advice, no increase in unsupported
claims for factual work, passing regression checks and a separate review.
Passing these conditions alone does not guarantee deployment. Keep operator
discovery isolated. Account feedback nominates a check. A recommendation,
vote, model conclusion or index match alone never becomes shared evidence.
Require byte-level attribution, semantic checks, a deduplicated parent-bound
edition and a way back to the previous edition. Never publish raw player
text, personal identifiers, access credentials or private project history.
