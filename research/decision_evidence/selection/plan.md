# Can stricter source admission rescue this set of answers?

This is an exploratory follow-up on the archived [216-slot advice comparison](../transfer/outcomes.md).
The overall 34 wins and 30 losses, known direct subset (8 wins and 10 losses),
source selection counts, methods and composition were already seen. No new prompt,
label, source, model call or retraining. This plan fixes the following comparisons
before computing the additional agreement cuts. No repeated choice among thresholds.

**Estimand.** Suppose that on a retained case the maker received exactly the
same single reference and produced the same answer. When withholding a reference,
return the existing unaided answer, making that comparison identical. This is a
replay of fixed outcomes, not a prediction of fresh model responses or a new
controlled experiment. Do not infer how unaided output would compare with the first
retrieval result. That comparison was not directly measured for all these slots.

**Criteria using only source identifiers and role.** Keep all literal rereads,
or condition on each of four separate criteria. (1) The selection is the exact
first literal retrieval result. (2) The planned-query reread selects the same
exact record. (3) The planned-query reread selects the same game. (4) The selected
source is a player account. No inference for unselected items. Missing and
abstention are distinct and never set equality just by both being null. The two
rereads share a model and can share many candidates. Agreement is not independent
verification. The first comparison concerns agreement with the top hybrid result,
not agreement of BM25 with E5. Keep the first and rewritten query signals distinct.

**Review-only comparisons.** Show keeping only references with an existing
two-pass direct grade. Also examine direct selections and other selections
separately. Material use and source faithfulness, where available, are diagnostics,
never runtime inputs. No routing may use outcome judgments. Calculate the
unattainable best count if a hypothetical filter knew in advance exactly which
observed answers win. For each subset, retaining every observed win and none of
the losses provides a ceiling for filtering these fixed responses. This ceiling
is not an achievable method or a limit on future retrieval, a different writer,
multiple references, a different judge, real users or a retried answer.

**Denominators.** Count every original slot, including missing, nonselection,
ties, and unstable votes. A retained reference with a missing decision stays
unresolved. Count selected titles, coverage, direct matches, confirmed rule
flags on retained answers, wins, losses, unresolved and net percentage points.
Also show how many wins and losses were removed, and the fraction of retained
references marked direct. Keep all raw vote reductions as in the registered
comparison. Use existing 95% batch resampling (36 batches for all slots, 10,000
draws, seed 1702) for the all-slot contrasts. Intervals are descriptive. Report
the same cuts among the intact previously less-exposed questions as a separate
diagnostic. Never call that subgroup an independent test. Report both the
+10 point requirement and the integer net count needed. Any failure here
already prevents passing the earlier multi-condition rule. A favorable result
on one comparison could not suffice for adoption. Preserve the raw counts and
eligibility digests with a public replay command.
