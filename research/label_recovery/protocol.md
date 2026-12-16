# Can an English statement survive a disputed label?

This offline study asks whether a Steam review statement still conveys a useful,
faithful observation when its secondary annotations prevent publication. The
v0.4 field ledger supplies the population. Counts of genres, plans and rejection
reasons were available at registration. No panel text or ratings were examined.

## Sampling contract

* Include only English and Simplified Chinese Steam review strata with initial
  assessment `pass`, alignment `ok`, entailment `yes` and final disposition
  `unresolved-fields` (cases) or `published` (controls). Count **all** unresolved
  outcomes, including skipped, missing-cue and invalid checks. Report topic
  disagreement separately. Earlier checks can themselves be wrong.
* Group by the ledger's genre and `design_sample` (called `sample_plan` here).
  Exclude both precision samples, every packet in backfill and depth-round,
  and the four historical maker follow-up additions. Reject a match on the
  note key, source key, first 14 source SHA-256 characters or first 10 passage
  SHA-256 characters. These prefixes mirror the earlier precision audit and
  conservatively cover exact digest matches. Resolve legacy source aliases from
  the base edition. Keep each source and passage at most once in this panel.
* Draw 10 cases per genre by ascending SHA-256 of
  `funatlas-label-recovery-v1/case/{note key}`, breaking ties by note key.
  Use the original deckbuilder frame and the light plan in each other genre.
  Traverse genres alphabetically, skipping repeated apps. Select all cases
  before matching. No control availability, score or reading affects case selection.
* For each case in draw order choose a previously unused published control in
  the same genre, plan and source language. Prefer the same app and stratum,
  then the same app, then the same stratum elsewhere, then another stratum.
  Never use an app belonging to another pair. Break ties with the same digest
  rule using `control/{case key}/{control key}` in place of `case/{note key}`.
  Halt if quotas, source checks or matching fail. Do not substitute records.
* Rebuild original extraction, alignment, entailment and refinement with stored
  receipts. Check game, source, byte offsets, UTF-8, digest, candidate and
  publication binding. Retain just the original passage and original English
  statement with an opaque ID in the private rating file. Determine the order
  by a separate hash domain. Keep all linkages outside that file.

## Reading and estimates

A blinded reader assesses whether the whole statement is supported in context
and whether it identifies a concrete design observation. A useful, fully
supported statement is the primary endpoint. Uncertain items count as misses.
Report both components, paired outcome counts and differences, with descriptive
uncertainty for the main proportions. Break out topic disagreements and matching
quality. Small subgroups are diagnostic. Report the distinct games and potential
depth increase in the eligible pool as upper bounds only. Equal genre quotas,
the app cap and the restricted plans prevent a population prevalence estimate.
No row is approved, retagged or added to an edition as a result of this study.
