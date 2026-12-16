# Would a fresh model check keep the same observations?

Registered 15 December 2026 at 20:08 UTC after the original calibration and before either repeat. The motivation comes from [Rating Roulette](https://aclanthology.org/2025.findings-emnlp.1361/), which examined agreement within a model judge across repeated ratings. A developer can reproduce an output by reading the saved response. Repeating the same question with a provider is a different test.

## Design

Take the original 120 [calibration records](../../eval/v04/field/precision-calibration.json) in order and their [existing source assessments](../../eval/v04/field/precision-calibration.tsv). The original [model study](../../eval/v04/field/precision-study.json) has SHA-256 `761dda7e8b02e541737dea908ba3b14805a6a2bbc4483e7f77add4f30a3b77c3`. The original selected method is individual deliberation. It accepted 84 observations including 66 that passed source review. It had two incomplete replies. These outcomes are known to the author.

Use that run and two new rounds of 120 hosted calls each. Reconstruct each input using the frozen request builder and original source files, with the identical deployment fingerprint, prompt, order, settings and output schema. Check every request digest before sending the first request. Use separate private receipt directories for the repeats. Finish dispatching one round before starting another. A resumed process may reuse only completed responses from that same round. A matching input hash is required, and the request timestamps for a given input must increase strictly. Provider prefix caching may occur. Never resample a valid, invalid or incomplete reply in search of agreement.

## Measurements

Treat only an explicit pass as acceptance. Count the number of records accepted zero, one, two or three times, and the number with a non-unanimous keep decision. Repeat the latter calculation among records with three well-formed decisions. Report pairwise counts of decision flips in each direction. A change of rejection reason alone does not change the keep decision.

Compare each single run, a majority rule and unanimous approval with the same frozen assistant judgments. For each show records accepted, accepted among the 86 approved by the assessor, retained errors, lost usable observations and precision. Compare estimated provider cost using recorded usage and start time. Report the sum of the two new runs separately from the baseline, which is already in fieldwork costs. Do not deduplicate actual calls across rounds.

The assessor has no human labels. Provider outputs can be correlated. These were calibration items and one of the runs influenced method selection. This test is diagnostic only. No changes to the method, data, final independent precision test or ranking policy depend on it. A repeated decision can still be wrong.
