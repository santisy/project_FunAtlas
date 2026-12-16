# Source validation on new passages

Freeze the workflow before any generation on this sample. Select the first
20,000 fresh queue positions, 14,000 extension positions and the complete
recovery queue as a fixed sampling frame. Groups follow the existing
genre and language assignments. Remove any document marked as a previous
study, confirmation or relabeling pilot. Within each pool and genre draw
70 English and 30 Simplified Chinese priority passages by ascending salted
SHA-256. These 1,800 documents remain outside subsequent publication.
This measures precision in a deliberately balanced early sample of likely
candidates. It cannot estimate the fraction of useful reviews in the archive.

Use the one-topic writer without a prior statement. Both distinct original
text fragments must match. A personal action requires a first-person marker,
which is necessary but insufficient. Require the independent scores in
`verified_account.py` and an affirmative reasoning critique. The extra
condition and response must both clear a 0.90 score and span test, or both
are removed. No retry on an ambiguous judgment. A truncated or malformed
reply does not pass. Do not infer game rules or aggregate sentiment.

Mix up to 160 passes and 40 withheld proposals, chosen independently by
hash. Two isolated AI readers will each grade support, design usefulness
and all supplied fields, without seeing model decisions or the draw strata.
Use the intersection of the two positive readings for each measure. Target
at least 90% for support plus usefulness and 85% including every field on
at least 80 passing cases before broad use of this exact workflow. Publish
denominators and uncertainty even on failure. A miss calls for a fresh
sample before changing the production method. Never represent an AI
reading as a human label or make a sampled result a guarantee.
