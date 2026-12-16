# Separating a missing fact from its references

Recorded December 15, 2026 after the [single-game source check](serving.md). Four of eighteen answers correctly identified the missing fact yet distorted a detail while retelling nearby records. The client already supplies the cited paraphrases. An insufficient answer should identify the missing link in the requested inference. It can leave supporting details in their attributed records.

## Comparison

Reuse the exact final writer inputs from [the 54 source checks](../../eval/v04/reference/roles.jsonl). Run one standard Flash call with one format retry at most on each eligible input. Keep the evidence window, its order, the question and the brief constant. Exclude two requests classified as design and one with no records. That leaves 33 targets and 18 factual limits. Log every new completion. Do not retry transport errors. The additional ceiling is CNY 1 at peak rates.

The original answers are the saved MCP outputs. The new writer gets an additional instruction limiting restatements in an insufficient reply. It must keep the original scope and use the existing output schema. It gets no answer key, evaluation label, retrieved document outside the selected window, judgment or prior reply. Use the same citations, source roles and version fields in the subsequent review as in the second source check.

## Decision

For the 33 targets count how many outputs cite the designated record, and how many cite it in an explanation. Count missing or invalid answers as misses. Preserve case identifiers and both counts. For the 18 limits, an assistant sees the selected records, versions, question, requested boundary and answer. It sees no receipts or scores. Score the unsupported inference, whether the gap is addressed and whether narrower statements are grounded. Do not ship if either target count falls, any case overclaims, the gap count falls, a completion fails or fewer than 16 of 18 have fully supported narrower statements. Inspect flagged answers before deciding.

This is a development check on previously examined questions using a historical comparator. It does not test fresh questions or the planner. The readers are assistants and can disagree. Retrieval and answer sampling both vary. A useful citation can be accompanied by a weak answer.
