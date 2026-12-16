# What qualifies as a reference?

A playable decision needs a specific constraint, action or response. An attractive sentence can be faithful and still give a maker too little to investigate. A precise paraphrase can also carry the wrong timing or topic. This study tracks those failures separately.

## Development boundary

The first source-first check flagged 18 of 36 records. In a later check, 39 of 72 survived assessment of all fields. The 72 became the development set for testing field extraction. The retained machine records then went through [validation 02](../../eval/v04/field/validation.tsv). An assistant first inspected original passages, independently of the extraction model. Among 96 stratified records, 79 statements preserved the source, 69 also described a useful design constraint and 56 passed every field. These fractions describe this sample. The original decisions and denominators remain available. The 40 flagged keys are held regardless of later model judgments.

The next development comparison uses only the original [72 cases](../../eval/v04/field/confirmation.tsv) and their [field diagnostics](../../eval/v04/field/diagnosis.tsv). No claim from validation 02 is a demonstration in a prompt or a development target. The 96-case result motivated this change, so another disjoint check is needed before drawing conclusions. Separate source-first assessments will also cover the five additional genres and Wikipedia.

## Selection plan before observing scores

Compare direct record checks, splitting verification into concrete tests, and an adversarial review seeking a plausible error in the record. Examine small batches with and without Flash reasoning, plus their agreement in pairs. Re-read the original passage in its language. Require an identifiable game operation, no material additions or omissions, and evidence for attached labels. A missing or invalid verdict cannot qualify. The new check is an admission decision. It cannot silently rewrite a source.

Hold at least half of the 39 previously passing items available for retrieval when choosing among variants. Among policies meeting that floor, give residual unsupported or non-actionable statements three times the penalty of other retained failures. The remaining term is one point per withheld passing item for every five such items. Minimize the total. Break ties by projected off-peak spend. Report both retained and excluded items for every policy. Apply the selected policy without tuning on the next independent assessments. The original 72 labels were assigned to the earlier field representation. This comparison indicates likely failure modes rather than estimating precision of a new edition.

The design borrows the separation of [atomic factual checks](https://aclanthology.org/2023.emnlp-main.741/) and [ambiguity handling in claim extraction](https://aclanthology.org/2025.acl-long.348/). The game-specific questions concern player choice, the condition that enables it and whether a timing label describes the actual event. This is a project-specific comparison. The same hosted model makes several decisions, so their errors may correlate.
