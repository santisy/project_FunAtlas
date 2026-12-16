# Low-cost triage before game evidence extraction

Time and budget spent paraphrasing a generic review cannot improve the public
data. The question is how often a first-pass decision can prevent such work
without hiding valuable play details. The unit here is one safe, one- or
two-sentence review passage. A negative decision never deletes the source,
rejects other passages in the same review or confirms any game fact.

## Freeze the comparison

Use the same 720 items for each strategy. Sample 60 per genre from the
ranked selection and 60 more from documents outside it. Each set of 60
contains 40 English and 20 Simplified Chinese passages. These are diagnostic
strata with equal genre weights. They are not representative of traffic.
Select by a fixed hash from each cell, without reading any decisions.
The outside set takes the longest eligible window in each sampled document,
breaking ties by the earliest byte. The selection pipeline can exclude
documents because of rank, limit or safety. No new collection or download.

Isolate the grading from the screening. Readers see only randomly mixed
IDs and the original passage. For each item mark useful, uncertain or noise.
Useful means a specific game detail with an actionable choice, behavior,
constraint, gameplay signal or consequence. Uncertain includes mixed cases,
unclear subjects and possibly useful detail requiring more context. Noise is
clearly irrelevant to play or an empty assessment. Negative opinions, short
specific observations and rare features are eligible. Do not require good
English. A useful item may still fail a later factual check.

Compare keeping all passages, the existing eligibility and coverage sampler,
a compact Flash decision in batches and, if enabled, a light discriminator.
Measure the share of useful passages missed, the purity of skipped material,
the fraction of uncertain passages skipped, and workload reduction. Report
counts per stratum, language and genre. Treat malformed responses as
uncertain. Do not train on the assessment items or their external labels.
Report a new label audit if any tuning uses those judgments.

A candidate skipping policy needs conservative handling of uncertainty.
If useful passages are lost, preserve their IDs as misses. A small sample
with zero observed misses still has a nonzero upper bound. Keep an audit
sample from the low-score tail. Do not report an avoided call as saved
money without charging the screen and estimating the downstream work
that would otherwise have happened.
