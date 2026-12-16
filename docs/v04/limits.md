# Should an insufficient answer repeat the evidence?

**We kept the existing factual writer.** The [candidate](../../src/funatlas/studio/source_limits.py) asked for a short statement of the missing fact and the evidence needed to resolve it. Supporting detail could stay with each attributed citation. Narrower claims scored better, but the [deployment rule](limits-plan.md) also required both designated citation counts to hold.

## A fixed set of evidence

We reused the final questions, briefs and ordered evidence from the [second source check](source-check.md). Of 54 requests, two were classified as design (`r17`, `r33`) and one had no records (`r27`). This left 33 factual targets and 18 questions about the limits of the evidence. The comparator was the [saved MCP answer](../../eval/v04/reference/roles.jsonl). DeepSeek Flash wrote each candidate answer once without seeing the previous reply, key or evaluation. All 51 calls completed at an estimated CNY 0.136 at peak rates.

| Measure | Original | Candidate |
| --- | ---: | ---: |
| Cited the target, out of 33 | 32 | 31 |
| Cited it in an explanation, out of 33 | 32 | 31 |
| Asserted the unsupported inference, out of 18 | 0 | 0 |
| Addressed the missing fact or refuted the premise, out of 18 | 18 | 18 |
| All narrower statements supported, out of 18 | 14 | 17 |

**One answer accounts for both declines.** In `r23` the maker asked about an unnamed idle game's upgrades and long waits. The original cited two players. The candidate kept only the *Idle Pixel Fantasy* account, where permanent upgrades seemed to change a wait by about ten minutes. It omitted the designated *Zero IDLE* account criticizing raw stat increases and enormous waits. The retained example is relevant. The fixed key penalizes its substitution.

**One detail still lacked a citation.** In `n31` the candidate declined to infer why *Check vs Mate* lacked a thinking-time control. It cited a player's long wait, then mentioned a second player's campaign capture problem. A second record was available to the writer, but the answer left that claim outside its cited evidence. The [reviewer](../../eval/v04/reference/limit-judgments.tsv) saw only the selected citations, including versions.

The candidate exceeded the minimum of 16 fully supported answers. The [original](../../eval/v04/reference/role-judgments.tsv) and candidate reviews used assistant judgments on reused questions. Generation and reviewer variation limit the comparison. Retrieval was held fixed.

## Verify

The [checker](../../scripts/studio/reference_limits.py) reconstructs the inputs, replays [saved calls](../../eval/v04/reference/limits.jsonl) and verifies the judgments and [decision](../../eval/v04/reference/limits.json) offline.

```sh
uv run --offline --frozen python -m scripts.studio.reference_limits
```
