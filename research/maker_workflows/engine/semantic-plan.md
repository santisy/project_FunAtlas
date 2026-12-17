# Does semantic search help the client answer the original question?

The retrospective opportunity study located at least one directly supportive
statement in the first eight semantic matches for 9 of 42 free questions,
compared with 5 for anchored search. It never tested what the client would
do with those matches. Use fresh tasks to test this existing v0.5 option.
This is the final confirmatory client comparison for this engine selection.
No further tuning, collection or paid API calls.

* Two isolated authors each provide 18 English questions, three per genre.
  Ask about a concrete interaction or player reaction. Avoid game names.
  One concerns an action, one an opinion and reason, one a response to
  interface or feedback. Use an observable criterion per question.
  Authors have no access to notes, search methods or prior questions.
* Independently draw 12 public accounts, two per genre, excluding games from
  both earlier target draws. Freeze the sampling procedure before the draw.
  A third author sees only the assigned genre and statement. Write a natural
  request which one account can support, and a minimal change to one condition.
  Do not assume no other sources answer that edit. Grade the answer and
  the supplied records. Keep target-key retrieval a separate metric.
* Compare find_examples on a pinned vector installation with match equal to
  anchored or semantic. Hold question, genre, channel players, eight-record
  limit, one search, one inspection, record fields and client instructions
  constant. No model planner, aliases or task metadata. Each task goes
  to one isolated client per distinct packet. Hide method, key and scores.
  Six independent Codex clients in balanced assignments must never see
  both variants or both questions in an edited pair. Require one citation
  or abstention, at most 60 English words per answer. Retain errors.
* Two new independent assessors see both answers in randomized order with
  criterion, statement and limit. Require agreement on direct and useful
  and keep unsupported claims flagged by either assessor. Count all cases
  and disclose limitations and per-question losses. No post hoc tie break.
  The same model family is used throughout. Results concern English
  paraphrases and answer content only.

## Decision

Primary outcome is joint direct answers on the 36 free questions. A
directional recommendation for free questions requires a gain on this
measure, no loss in jointly useful answers in that group, no increase
in unsupported counts in any of the three groups and no decrease in total
direct answers. Show the two-sided exact paired sign result, effect counts
and uncertainty. Even a directional recommendation does not authorize
replacing the default without independent confirmation. A failure keeps
semantic search available as an explicit second look. Never use this test
to approve the hosted assistant, an autonomous workflow or data scaling.
