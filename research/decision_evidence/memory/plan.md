# Can a maker reuse earlier runs?

This is a secondary test on the four previously enumerated scenarios. Their sizes,
outcome distributions and single-question search performance are already known.
Freeze this plan before computing the sequential comparison. This is a policy
simulation on recorded tables followed by a separate integration check.

* Process every terminal route once as an incoming run. Sort within each scenario
  by the SHA-256 of canonical JSON ["local-evidence-reuse-v1", seed, path].
  Start empty at the beginning of each 32-run block, including the final partial
  block. Use 1702 as primary and 1703 and 1704 for order sensitivity.
* Every question supplies one already completed run in either condition. Keep
  successful incoming runs as observations too. For each loss allow up to 16
  further complete starts, stopping at proof, and compare the same priority with
  and without prior observations. Run latest change and fewest edits separately.
  Use the unchanged planner from the single-question study. Reuse only earlier
  complete observations in the same block, both supplied and actively sought.
  The search sees no future paths, other condition, answer labels beyond reached
  endings, or past recommendations. Each comparison starts both arms from zero.
* Count every extra start, including those that produce no proof, and report
  total cost including supplied runs. Never preload full tables or assume an
  uncharged discovery phase. Report optimality proofs by 0, 4, 8 and 16 extra
  starts, any observed witness, paired gains and losses, by scenario, by block
  position and pooled. The primary slice excludes incoming paths that either
  arm already tried in the same block. Show all losses too. Exclusion uses only
  past trials and is visible only to the grader. Report savings on the complete
  stream even when discussing this slice.
* Verify every proof, witness and contradiction after searching, using exhaustive
  routes. Record reproducible receipts and path digests. These are dependent
  trajectories from two small games. No significance claim, no timed inference
  benchmark, no claim about enjoyment or a production cache.
* Negative control. Deliberately compare the same input labels across alternate
  versions or rules outside the planner. Count invalidated wins, different goal
  results and changed answers for common losses. Reject reuse after a declared
  change or contradictory measurement in the client test. A caller who conceals
  a change can still invalidate a proof.
