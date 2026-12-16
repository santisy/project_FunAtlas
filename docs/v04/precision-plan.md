# A precision test for game design evidence

Registered 2026-12-15 16:07 UTC. The cross-genre preview is still being assembled. No new calibration or test items have been selected. The [previous policy](admission.md) and its evaluation remain fixed. In a 96-record deckbuilder sample every byte range resolved, but only 62 claims survived independent assessment of the statement, design utility and attached fields together. Those outcomes motivate a separate experiment. None of those records is an input to choosing the new policy.

## Population and assessor

Use observations that survived both admission decisions. Keep the 1,244 deckbuilder titles and the 400 screened games in the other five groups for calibration. Use the complete six-group release candidate for the final test, including the lighter discovery sample. Do not mix Wikipedia into either study. Its [article audit](wiki.md) has a separate frame and rubric.

For calibration take 20 records per group. Within deckbuilders take five English reviews, five Simplified Chinese reviews, five changes and five discussions, in that order. Within each other group take eight English reviews, eight Simplified Chinese reviews and four changes. The separate final test takes 30 records per group from the selected policy's survivors. Use eight English, eight Simplified Chinese, six changes and eight discussions for deckbuilders. Use twelve English, twelve Simplified Chinese and six changes elsewhere. Report shortfalls without substitution across cells.

Within each group and channel order by ascending lowercase SHA-256 of UTF-8 `funatlas-precision-1/calibration/` or `funatlas-precision-1/test/` followed by the observation key. Break ties by key. Prefer one record per title within each cell, then complete that cell in rank order. Never repeat a source or discussion thread within a sample. The source-first assessor's frozen exposure mask excludes previously assessed records, sources, passage digests and discussion threads. Exclude the [ten records explored for date linkage](../../eval/v04/field/chronology-pilot.tsv) and their source passages. Exclude calibration material from the final test. Freeze sample counts, ordered keys and input hashes before revealing proposals.

The same coding assistant uses the [four-axis rubric](community.md#scoring-before-release), first viewing only the original passages. It must finish assessing all passages before seeing proposed records, and cannot see model screening decisions during that process. A missing source is a failure. The assessor is separate from DeepSeek. This is an assistant audit, with no human labels. Publish decisions, reasons, coverage and limitations. Withhold every known failure even if it would otherwise pass. Keep pre-removal denominators.

## Alternatives

1. **Original** uses the two earlier checks unchanged.
2. **Reconstruction** first asks Flash to record an observable game operation, outcome, scope and expressed appraisal from the passage alone. A separate call compares this reconstruction and the original passage against every field. A missing or rejected prerequisite fails closed.
3. **Countercheck** asks for a concrete material defect, the action and the outcome, testing the statement and labels separately. This direct check sees the proposal and source together.
4. **Deliberation** uses a single record and low-effort Flash reasoning to check subject, applicability, observed operation, appraisal and classification. Only a constrained verdict and receipt survive. Truncation is a failure.

Compare each single check and every nonempty intersection of checks 2–4. Use one example per request in each method. The two-stage variant may skip its second call on a rejected reconstruction. Freeze prompts, parser and scoring code before calibration. The evidence, thresholds and development data from earlier studies remain unchanged. No per-genre tuning or automatic rewriting of a source is allowed.

## Selection before scoring

The reference label is all-fields success. Among policies retaining at least 30% of the passing calibration items overall, at least three items per group and an estimated off-peak spend of at most CNY 6 per thousand inputs, maximize F0.5 on the pooled judgments. The score weights precision more than recall. Break ties by fewer retained statements that fail fidelity or utility, then lower estimated spend, then alphabetical method names. Report retention, residual failures and losses for each policy. The original option has no incremental cost and is eligible if it meets the coverage requirements.

Use the winner on the complete candidate set, without tuning it on the next 180 cases. Report final all-fields success, faithful and useful statements, per-channel denominators and source coverage. The fresh test measures the surviving set. Sampled strata, different game mixes and repeated titles rule out a population-wide estimate or an inference of matched improvement. These checks cannot prove that a reported experience generalizes, that a developer implemented an announcement or that a change improves a game.
