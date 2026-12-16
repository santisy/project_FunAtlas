# Checking a pair of phrases before showing it to a maker

Registered 15 December 2026 at 19:48 UTC, before requesting phrases or scores for this comparison. This is a follow-up to the [55-account development study](detail-plan.md). The earlier study revealed specific ways a short phrase can change the meaning. The question here is how often one additional check catches an error and how often it removes a good pair.

## Accounts and independence

From the retained player observations take every pass in [validation](../../eval/v04/field/validation.tsv), [admission validation](../../eval/v04/field/admission-validation.tsv) and [additional group validation](../../eval/v04/field/casual-validation.tsv). Order keys by ascending SHA-256 of UTF-8 `funatlas-cue-check-v1/` plus key. These 87 accounts from 81 titles consist of 67 reviews and 20 discussions. They have no source or passage in common with the first study, but nine titles overlap. Existing assessments favored complete, useful observations. Those assessments did not score the new phrases.

The English statements have SHA-256 `6a6308fb6c58d44a345633dba90a7715187662c3327065f95df5f99f7054c202` and the private source view has SHA-256 `861d20df898240950b2f5fc6ac854ac314495dfb185e2c9f8af914bf3d0704f7`. Both use the same JSONL format as the earlier study. The sample is separate from the final precision test and the retrieval questions. No change to the released evidence, admission methods or index will follow from this test.

## Procedure

1. Have the same assistant as in the development study read every passage before seeing the proposed statements. Have it assess all statements for availability under the [original rubric](detail-plan.md#rubric-and-reporting). Seal the sheet before asking it to review the pairs.
2. Obtain one Flash completion per statement with the original copying prompt and parser. Apply the same length, alignment, uniqueness and overlap requirements. Do not repair malformed output. Each valid pair is a candidate. Seal and randomly order all candidates. Submit every candidate to the assistant, hiding the additional check.
3. In a separate Flash request show the English statement with the two phrases. Accept only an explicit decision to keep both intact. Ask the model to check the link, timing, goal, actor, attribution, modality and scope. Missing or invalid verdicts fail closed. Use the same model and deployment, with reasoning mode disabled. No request receives the source passage or another assistant's judgment. No resampling or tuning after seeing results.
4. Score the original phrases in isolation against both statement and passage. The independent assistant must record an English reason per distinct pair before seeing model decisions. It has seen the failure types from the first study. Keep disagreements with the original availability reading.

## Outcomes

The primary table is a paired count of accepted and withheld candidates by assistant pass and hold. Report the number of usable pairs per 87 accounts and the proportion usable among emitted pairs before and after the extra check. Also report abstentions, invalid outputs, missing verdicts, added cost, counts of initially eligible statements and counterexamples. Separate conclusions on faithfulness from conclusions on coverage. This is a descriptive assessment by an assistant. It does not show that short phrases can replace the full statement or that the advice changes player experience.
