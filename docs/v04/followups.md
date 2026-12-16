# Can a maker challenge a rule?

**We kept the existing follow-up writer.** The [candidate](../../src/funatlas/studio/followups.py) treated a requested change as a hypothesis unless expressly forbidden. It asked which player choice the change might erase. The [plan](followups-plan.md) required more full passes on editable rules, no loss of full passes on fixed rules and no drop in feasibility on either group. Feasible replies on fixed rules fell from eight to seven.

## Paired comparison

We reused [12 fixed-rule cases](../../eval/v04/dialogue/constraints/cases-checked.json), added [eight editable cases](../../eval/v04/reference/editable.json) and examined two Sky Post follow-ups separately. Both writers received the same context and used hosted DeepSeek Flash, a 1,700-token drafting limit, the same feasibility check and at most one rewrite. Only drafting and rewriting instructions varied. The first writer alternated by case.

An assistant [scored the answers](../../eval/v04/reference/decisions.tsv) with the sides randomized and the checks withheld from both writers. Feasibility includes arithmetic, experiments and fallback actions. A reply also had to address the latest decision and explain how the earlier advice changed, then give a test with a reachable outcome that could vary. Missing or withheld answers scored zero throughout.

| Cases | Writer | Feasible | Addressed decision | Test | All three |
| --- | --- | ---: | ---: | ---: | ---: |
| Fixed, 12 | Original | 8 | 11 | 9 | 6 |
| Fixed, 12 | Candidate | 7 | 12 | 10 | 6 |
| Editable, 8 | Original | 2 | 3 | 5 | 1 |
| Editable, 8 | Candidate | 3 | 6 | 6 | 3 |
| Sky Post, 2 | Original | 1 | 0 | 1 | 0 |
| Sky Post, 2 | Candidate | 1 | 2 | 1 | 0 |

In `beat` the candidate correctly identified when breaking a hold to tap would tie a completed hold at four points and when it could earn six. It proposed counting completed holds per overlap. In `fountain` it twice described the starting supply of eight units as a cost. One inaccurate premise can survive the automated check.

**Rubric correction.** The archived `word` check says at most three letters can be revealed before a guess. Four tries are available and the first reveal is free. One free reveal plus three paid reveals exposes **four letters**, leaving one try to guess the five-letter word. The scorer knew the correction. The original answer was withheld and the candidate passed all three checks. Excluding this case, both writers were feasible on 2/7 editable cases. The original passed all checks on 1/7 and the candidate on 2/7. The fixed-rule loss still blocks adoption.

## Two Sky Post probes

The [game trial](trials/results.md) used the earlier engine. These later probes reconstructed context from a [recorded dialogue](../../eval/v04/reference/rolecheck.jsonl). The makers never received these experimental replies during the trial.

- **Forecast challenge, `maker-2`.** The original withheld its reply. The candidate moved fuel information into an existing note, but its test left a correct draft prediction undefined when both cards were playable and fuel could be rebuilt.
- **Fuel or wind, `maker-3`.** The original offered another hint and deferred the requested rule choice. The candidate proposed a stronger Sprint with at least three fuel. Its blanket five-kilometre fallback also covered turns below the two-fuel cost, where the brief required two kilometres.

## Session memory and verification

The [MCP session](../../src/funatlas/studio/design_mcp.py) separately retains the maker's last nonempty brief. For design and rules follow-ups, [continuity](../../src/funatlas/studio/continuity.py) restores that text when omitted and prioritizes the previous question within six retained lines. A replacement brief supersedes the old one. A project reset or disconnection clears the previous conversation. Restoration happens after planning and retrieval and leaves factual search unchanged. The writer comparison cannot isolate the benefit of memory.

The original withheld five replies across 22 cases and the candidate withheld two. Their 60 and 54 model calls cost an estimated CNY 0.161 and 0.158 at peak rates. These small development samples and one assistant's ratings cannot establish player preference. The [offline checker](../../scripts/studio/followup_check.py) replays [saved calls](../../eval/v04/reference/decisions.jsonl), restores the masked assignments and verifies the [scores](../../eval/v04/reference/decisions.json).

```sh
uv run --offline --frozen python -m scripts.studio.followup_check
```
