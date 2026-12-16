# Interrupted study protocol

The frozen jobs began on 2026-12-15 at 22:09:19 UTC after verifying the registration, selector, question hash, dataset and vector edition. The unmodified retrieval program stopped on `q08`. The unmodified MCP client stopped on `unknown/2`. This amendment at 22:11 UTC precedes any remaining request and any masked panel. Preserve the first outcomes, all costs and the [original protocol](protocol.md).

| First records | SHA-256 |
| --- | --- |
| Seven cached plans | `61664481cd3cb6b0e10e75cb651c80fb82dba5a12a5f1f637d0de434a4162ba5` |
| First stdio session declaration | `23cd9025472d574da5ba582b5a099ea3eafd737948bc30477443dc7d16cf8b85` |
| First five successful replies | `7fce4c99d5d557ecd6e3c5a1cc109b3e0dc6ac96c131576ac1609a6e99668d92` |

For `q08`, two metered planner replies reached the frozen parser and neither yielded a usable plan. For `unknown/2`, one planner reply reached the writer, then the MCP tool failed after two metered answer attempts. Matching exact input digests recovered the five usage records. The ledger keeps no response text. It cannot distinguish JSON syntax from a specific schema error in those replies.

Keep every existing attempt and continue once per untouched case. Preserve the registered schema retry and the existing follow-up check, including its one possible rewrite. Record failure receipts separately. A private recorder around the same metered model can retain subsequent study replies for diagnosis. Do not change preprocessing, prompts, model deployment, constraints, answer validation, candidate generation, target keys or masked criteria.

- Count all 72 questions. A failed plan produces no scoped candidates and receives zero credit on both methods that require a plan. Each independent arm still runs. Use the frozen comparison with no expansion phrases for the arms that can run without a plan. This gives the legacy method its existing direct search fallback. Also report results restricted to completed plans. Compute scope compliance only for observed scopes.
- Continue with `opening` using its original reset request in a replacement stdio process. Start `fresh` in a distinct new process as planned. A failed consultation earns no credit. Stop any dependent turns of its scenario and count them unavailable. Continue the next independent scenario with its original reset. Retain the original process declaration and distinguish planned from actual coverage.
- Mask only complete evidence pairs. Record excluded cases and failures. The implementing assistant and a second assistant will independently freeze their assessments before seeing the assignment. Retain both sets of ratings without adjudication. Compare the number of matching binary judgments overall and by criterion as an exploratory diagnostic. The implementation review remains the primary rating.

## Recorded outcomes

The [continuation](../../../scripts/studio/v4_dialogue_collect.py) preserved all seven earlier plans, bound the two failed receipts to the first and repair prompts for `q08`, and asked the same frozen planner only about `q09` through `q72`. All 64 returned a plan on their first attempt. The [rankings](retrieval.json) contain all 72 questions. The legacy fallback also missed the designated record on `q08`. With and without that case the top-five hit counts are 63 for scoped search and 52 for the earlier strategy. Repeating the SQL and vector comparison from the same [stored plans](plans.json) reproduced the exact output bytes.

The [remaining MCP cases](../../../scripts/studio/v4_dialogue_resume.py) used the same server function over stdio and the same DeepSeek meter. The original request dictionaries, reset semantics, processor, writer, evidence controls and probe functions remained frozen. The [transport record](consult/transport.json) lists actual coverage. To reconstruct the initial declaration, append `opening` to the first session's scenario list. To reconstruct the first saved replies, take the first three scenarios through `unknown/1`. The [audit](../../../scripts/studio/v4_dialogue_audit.py) verifies both against the original fingerprints above.

| Turn | What the stored evidence establishes | Treatment |
| --- | --- | --- |
| `unknown/2` | One planner attempt and two answer attempts. Both writer input digests match the source task, prior designer lines, earlier suggestion, exact game and review filter, empty records and unchanged challenge. No accepted reply. | Tool failure. The response field responsible is unknown. |
| `opening/1` | Two rules plans extracted all seven draw parameters. Both returned an empty search list, failing the minimum length check. | Tool failure. No live arithmetic result. |
| `opening/2` | Depended on a turn that failed to commit. | Unavailable. Never submitted. |
| `fresh/1` | Two plans classified the request as design and returned empty search lists. The parser rejected both. | Tool failure. No evidence of successful live isolation. |
| `scope/3` | The writer received ten idle records. Two feasibility checks rejected the proposed changes. | Returned clarification, failed design answer. |

The [turns](consult/turns.json) retain the four rejected structured planner replies for `opening/1` and `fresh/1`. Running their original validator reproduces `searches.too_short`. Nothing in those replies specifies the cause of the two earlier failures. Only the independent remaining scenarios were attempted. Every returned answer was checked against the pinned edition. Every citation list was inspected over MCP.

All six eligible pairs reached the [masked panels](consult/panels.json). Their canonical digest was `b8841846ee0f047cd4add88553a3508f00a2174065cdde55ffec68c99c0d796c`. The [primary review](consult/review.json) was sealed with file SHA-256 `d820019ff9041ca1bddf6f2e32567eb3088d84ce5d78fdafed7c195cf2e6d48d` and [second review](consult/review-2.json) with `495dcc029ddedbcd578e58a41ace296cb838f2497697337be725d56d8ced3795`. Both preceded opening the assignment. The [ratings](consult/ratings.json) show 42 of 48 binary judgments in agreement.

## Verification limits

The initial planner failure and writer failure were reconciled using their exact request hashes against the local meter in read-only mode. The final join checked all 147 requests by digest and stage during the registered runs. It matched token counts, latency, model, fingerprint, normal termination and the peak-rate amount. The public projection sorts by request digest and includes stage, model, deployment fingerprint, digest, counts and latency. It excludes account identifiers and any rejected drafts. The offline audit checks the digest of that projection. It requires no access to a user's ledger. Like the original receipt checks, this detects inconsistency with the captured study. It provides no provider signature or independent verification of the bill.

See the [results, failure analysis and commands](../../../docs/v04/engine.md#registered-retrieval-comparison) for the distinction between finding an example and making a better recommendation.
