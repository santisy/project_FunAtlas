# Preserve explicit play constraints before adding topic labels

The [independent reading](../../docs/v05/data/independent.md) missed both
quality targets. Interacting features were sometimes linked more strongly
than the source allowed. Labels also rejected usable passages. Test the
following combined procedure on 2,520 new priority documents. There are
no interventions on retrieval or answer generation.

* Use the first 35,000 ranked, 22,000 extended and all 12,688 recovery
  positions. Remove the full development, confirmation, relabel and both
  earlier 1,800-document trials. For each of six discovery cohorts per pool
  draw 100 English and 40 Simplified Chinese priority passages by a new
  salted hash of the document. Keep this entire draw out of publication.
* Write two original-language anchors before the English clause. Ask for an
  object or action and a specific related constraint, consequence or assessment.
  A first Flash reader inspects the source, mechanic, topic, statement and
  type. Only affirmative cases receive additional classification.
* Decision scores the statement against the passage without the suggested
  labels. Require at least 0.25 on each proposed type and topic, 0.65 for
  scope and 0.70 for usefulness. The lower label threshold allows a second
  plausible classification when topics overlap. A separate Flash request
  without those labels must affirm the content, produce the same type and
  select the same topic among at most two. Abstentions and malformed replies
  are held. Do not add sentiment, condition or response fields.
* Mix a deterministic sample of up to 160 passes and 40 held proposals.
  Two new isolated AI readers grade support, usefulness and fields. Require
  at least 80 graded passes, 90% doubly endorsed core statements and 85%
  doubly endorsed complete records as in the earlier plans. Reproduce from
  receipts before unmasking. Report uncertainty, false holds and failures.
  Do not infer causation, real player outcomes or factual precision from the
  aggregate. Preserve every candidate and exclude known disagreements from
  any active edition.
