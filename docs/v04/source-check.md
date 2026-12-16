# When a second search helped

**Searching other source types within one known game recovered two developer announcements.** A separate attempt to answer an unnamed question returned an unrelated game. A citation needs both a relevant source and a faithful account of what it says.

## Two development runs

The [MCP client](../../scripts/studio/reference_recovery.py) reused the 36 questions from the [planner comparison](reference.md) and added [18 controls](../../eval/v04/reference/negative.tsv) asking for details such as intent, prevalence or first release. Each run used the base edition, a fresh project per `consult_design` call and `inspect_evidence` for every cited set. Targets sent the question and brief. Controls sent the question alone. The server received no answer keys or scoring criteria.

The [first plan](source-check-plan.md) allowed one further search after an insufficient factual answer. The model could decline, rephrase the event or correct an inferred source type. The [second plan](serving.md) also opened the search to other source types within one resolved game when the same inferred type would repeat. Explicit filters remained binding. The questions supplied no explicit filter arguments. A replacement had to cite a new source. A partial answer could replace a citation-free answer while keeping its `insufficient` status.

Both runs kept the original primary planner. A separate fallback allowed an alternate planner after two invalid completions. Neither run needed that fallback or a format retry. All MCP requests completed.

| Measure | [First run](../../eval/v04/reference/followup.jsonl) | [Second run](../../eval/v04/reference/roles.jsonl) |
| --- | ---: | ---: |
| Target supplied to first writer, out of 36 | 31 | 32 |
| Target cited in first draft | 29 | 31 |
| Target in selected evidence | 31 | 34 |
| Target cited in delivered answer | 29 | 33 |
| Explanations / insufficient / clarifications on targets | 30 / 4 / 2 | 32 / 3 / 1 |
| Explanations / insufficient on 18 controls | 1 / 17 | 2 / 16 |
| Follow-up decisions, across all 54 requests | 20 | 19 |
| Searches declined / performed | 9 / 11 | 10 / 9 |
| Additional drafts / replacements | 0 / 0 | 7 / 6 |
| Model calls / estimated peak CNY | 128 / 0.2176 | 134 / 0.1940 |

All 11 first-run searches returned no new records. In the second run, two searches found nothing new and one new draft left the original answer in place. The only designated citation gains within a request were `r08` and `r20`. Fresh generations differed before the second search, so the difference between runs cannot establish a treatment effect. The [results](../../eval/v04/reference/quality.json) separate these requests from the diagnostics below.

## Review of all six replacements

- **Two explanations.** A *20 Small Mazes* announcement confirmed a main-menu movement fix after options or credits (`r08`). An *Antimatter Dimensions* announcement said achievement 118 improved the Sacrifice autobuyer (`r20`). Each describes a reported change. Current behavior remains open.
- **Three useful partial answers.** The boss interval in *Kill the Brickman* (`n01`) and maintenance duty in *Train Fever* (`n13`) left designer intent open. The menu fix (`n08`) identified no controller models.
- **One irrelevant partial.** With no game resolved, a source-type correction surfaced *Super Movie Tycoon* script attributes for an internet café game's script kid unlock (`r21`). The answer acknowledged the gap and earned no target credit. Restrict partial replacements to a single relevant game.

## Factual precision

A different AI reviewer assessed each run's controls with the question, missing inference, delivered answer and cited statements and limits. Reviewers saw no provider or search history. In each run, **0 of 18** asserted the unsupported inference, **18 of 18** addressed the gap or refuted the premise, and **14 of 18** passed every narrower factual check.

The first reviewer saw a panel that omitted `version`. Two flagged dates were present in the actual citations, 2026-03-02 for *Tower of Jank* (`n02`) and 2024-12-17 for *Antimatter Dimensions* (`n20`). We preserved the [original ratings](../../eval/v04/reference/judgments.tsv). Other concerns were an uncited list of review topics (`n01`) and the recipe claim below.

The [second review](../../eval/v04/reference/role-judgments.tsv) included versions. Four answers still need precision work. None was a replacement.

- `n09` split one *Sizeable* player's comments on simplicity and small levels across two speakers.
- `n15` again attributed general clicking delays in *Lemon Cake* specifically to recipe selection.
- `n25` added a sustained-note category to a moving-sphere scoring rule in *Holodance*.
- `n33` generalized repeated placement in the same nearly full *Clue/Cluedo* room to a lobby.

## Separate diagnostics and verification

The [diagnostic suite](../../scripts/studio/v4_incidents.py) repeated 14 selected turns in two sessions per run. The [initial run](../../eval/v04/reference/initial.jsonl) marked two cited answers insufficient (`q62`, `q69`). The [factual writer](../../eval/v04/reference/factual.jsonl) explained both, but `q08` failed twice in planning. The failed completion bodies are unavailable. A [separate valid completion](../../eval/v04/reference/diagnostic.jsonl) for the same first input cannot explain that failure. The [first follow-up](../../eval/v04/reference/release.jsonl) recovered the dice-shop complaint. The [second](../../eval/v04/reference/rolecheck.jsonl) also recovered the *Station to Station* drag-and-pause announcement (`q15`).

The [offline checker](../../scripts/studio/reference_release.py) rebuilds the scores and review panels. [Receipt checks](../../scripts/studio/reference_proof.py) bind reconstructed model inputs to hashes and check stage order, scope, evidence budgets, citation membership, replacements and inspection digests. They cannot authenticate discarded drafts or their reported citations, establish ranking quality, or certify source truth and paraphrase accuracy.

```sh
uv run --offline --frozen python -m scripts.studio.reference_release
uv run --offline --frozen python -m scripts.studio.reference_recovery --same-game --verify eval/v04/reference/roles.jsonl
```
