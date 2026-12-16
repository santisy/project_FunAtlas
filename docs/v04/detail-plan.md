# Recovering a condition and a response

Development protocol, 15 December 2026. The main admission policy, precision study and retrieval questions stay separate. This exploratory study cannot change the records or indexing used in any of them.

## Reason for this check

Before collecting these results we inspected a partial snapshot. Of 10,470 new player accounts, 433 had separate fields for both a condition and a reported response. In 1,865 cases the existing verifier had suggested both strings. For 631 of those it was possible to find both suggestions verbatim in the paraphrase. The current parser also checks the source appraisal, span length and word boundaries. An empty field might reflect an absent premise, an omission during summarization or an extraction problem.

Use all 55 player accounts in the [precision calibration](../../eval/v04/field/precision-calibration.tsv) that passed the independent assessment and survived the selected screen. Six already had both fields populated. This is a favorable, previously assessed development sample. The author has seen aggregate availability. Do not sample or view the final 180-case test for this study.

## Procedure

1. Order the keys by ascending SHA-256 of UTF-8 `funatlas-fields-dev-v1/` plus key. Freeze the ordered sources and summaries by digest. A separate assistant first reads **all** original passages. It then reads their English paraphrases and records whether each could yield a supported pair under the rubric. Seal this reference sheet before asking it to judge candidate pairs.
2. Keep the existing fields as a descriptive reference. Compare two new one-record Flash requests. Both receive the same English statement and numbered words. One must copy exact text. One must give one-based inclusive word positions. Alternate request order by row, starting with copying. Make a single attempt per form. Count incomplete and invalid results. Use the returned cost receipts. No source excerpts are sent in these new requests.
3. For each form, require two unambiguous and disjoint phrases of two to fifteen whitespace-delimited words and at most 140 characters each. Strip outer punctuation when reading a selected range. A copied string must resolve to a unique range. Treat an explicit empty pair as abstention. Reject guesses that cannot be aligned to the statement. Apply the same text checks to any existing pair. No rewriting or overlap repair is allowed.
4. Show every distinct valid pair to the assessor with the statement and source in a shuffled order. Hide the method. One judgment per distinct pair per account applies to every form that produced it. Preserve disagreements with the original availability judgment. Record an English reason without private quotes or personal identifiers.

## Rubric and reporting

A **condition** names a specific state, action, constraint or trigger during play. A **response** names an attributed reaction, subsequent action or observed consequence of that condition. The connection must be explicit in both the statement and the original passage. A bare opinion about a named object, two unrelated features or a general time phrase cannot establish the pair. Preserve negation, modality, actor, scope and who attributes the relationship. A report or prediction stays attributed to its author. Never turn a request into observed behavior. Reject a fragment if the shortened reading changes its meaning or fails to identify either role.

The primary outcome is the number of usable pairs per 55 inputs. Also report pairs emitted, correct among emitted, abstentions, invalid formats or alignments, cost, unique gains and losses on the same records, and the number of accounts judged eligible by the initial reader. Keep ambiguous cases and errors. The assistant's judgments are subjective. A machine-readable split does not establish causality. These observations cannot estimate general performance or justify automatically adding fields to the main edition. Any change in production policy needs a separately sampled test.
