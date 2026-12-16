# Confirm the revised Decision 2 policy before using it to defer work

The first screen deferred 7 of 720 passages. All seven were called noise.
An exploratory threshold search on these 720 suggests that requiring
P(useful) at most 0.06 and P(noise) at least 0.55 catches 59 passages,
each labeled noise. This is a development observation. It does not
estimate the error rate on a new sample.

Freeze those two inclusive thresholds. Keep the same question, provider,
and eligibility checks. Compare with the original 0.02 and 0.95 policy
on 1,080 disjoint sources, including 60 English and 30 Chinese per genre
from the ranked unused pool and the same numbers from previously
unselected source documents. Neither arm uses scores to draw its cases.
Hash-sort each cell by source identity before joining any scores. No
calibration item, prior release item, study item, or recovered item
qualifies. Mask title, source, channel, rank, language metadata and decision
from independent AI readers. Keep the full mapping local.

Before production deferral, require zero invalid or missing results in
this check, at most 1% of reference-useful records missed and at least
90% reference noise among all deferrals, in aggregate. Report the count
and uncertainty even for zero misses. Also publish strata and abstentions.
Only explicit noise decisions can defer. Missing or blocked predictions go
to a separate operational hold. The low tail retains a deterministic 10%
sample for Flash review in production. Allow every evaluation passage to
reach Flash in a matched control unless a safety hold prevents processing.
Calibration and confirmation passages are withheld from the data release.
A source is never deleted by the screen.

Use a separate prospective quality audit for any attempt to publish Flash
results, with source and statement checks kept separate from indexing
field checks. The paired control and its error audit are development only.
