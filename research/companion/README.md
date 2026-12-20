# What can a game maker check?

In [*Colorful Recolor*](../../docs/demo/decisions.md#undo), a player reported that a wrong input forced a restart because the game lacked undo. When we hid that reaction, DeepSeek Flash said the player had used undo.

The distinction matters for design. A designer investigating that complaint could ask the following question.

> “How much correct work does a player have to repeat after one mistake?”

We tested two different abilities. First, could a model recover a particular recorded fact or reaction? Second, could it suggest a better change to a new game? [The retrieval results](findings.md#which-claim-survives-the-comparisons) support the first use. The [design comparison](findings.md#b-recommend-a-change-to-a-new-design) was inconclusive.

[Read the results](findings.md) · [Inspect a source](quality.md) · [Connect an agent](../../scripts/companion/README.md) · [Play Honey Hop](../../scripts/companion/demo/README.md) · [Reproduce the checks](validation.md)

## Follow a decision

| Example question | What you can inspect | What the result can establish |
| --- | --- | --- |
| What decisions remain after the game automates a chore? | [Design questions](../../scripts/companion/tradeoffs.json), [counts](census.json) and [two accounts from one game](example.json) | A conflict can reflect differences in farms, builds or player goals. |
| What if a player report leaves out a detail my game depends on? | [Scripted objection and recorded replies](example.json), [provider receipts](example-receipts.json), [review and revision rules](engine.md) | An objection can change this search. Publishing a change requires its own source and review. |
| Can a player still win after this choice? | [Browser observations and last recoverable moves](playtest.md), [repeatable losses](recovery.json) | One winning route shows the player can still win. To show they cannot, check every legal continuation. |
| Does the evidence improve a maker's output? | [One matched pair of game makers](maker/README.md), [model comparisons](findings.md) | A different decision and a different game do not establish a better player experience. |

## Read the evidence yourself

Run from the checkout. The first command writes a self-contained HTML file with 120 assignments in each of four tabs. The second replays both saved farm requests and verifies the intervening local search offline. Neither needs a provider account.

```sh
uv run --frozen python -m research.companion.explorer
uv run --frozen python -m research.companion.example
```

Open `dist/FunAtlas-Experiments.html`. Under **Player accounts**, search for `puzzle-13`. Under **Design advice**, filter for cases where the model alone was preferred. Under **Analogies**, inspect a reply that failed the original parser. Each comparison condition shows its supplied references and the original response, when available. The prompts, assignments and hashes are in the study archives.

## Test design

| Study | Protocol and inputs | Recorded results |
| --- | --- | --- |
| Specific change and open design tasks | [Plan](plan.md) · [Assignments](assignment.json) · [Scoring](scoring.md) | [Results](results.json) · [Interrupted votes](interrupted.json) · [Verification](verification.json) · [After removal](withdrawal.json) |
| A recorded player response | [Follow-up plan](conditional-plan.md) | [Results](player-results.json) · [Masked error check](reading.md) |
| Find a precedent without naming a game | [Plan](examples-plan.md) · [Recheck plan](recheck-plan.md) | [Results](examples-results.json) · [Recheck](recheck-results.json) |
| Write an analogy with a local test | [Plan](comparison-plan.md) | [Results](comparison-results.json) · [Missing grades](sensitivity.json) |
| Two isolated makers | [Matched setup](maker/plan.md) | [Tools and build outcomes](maker/results.json) · [Controls and layout](maker/interface.json) |
| Diagnose a loss on a fixed budget | [Follow-up plan](recovery-plan.md) | [Exhaustive comparisons](recovery.json) · [Browser check](recovery-browser.json) |

The 480 assignments in the reader cover **Developer notes**, **Player accounts**, **Design advice** and **Analogies**. The unnamed-game search, the paired game builds and the replay checks are separate studies with their own denominators. The original decision rules cover the specific change and open design comparisons. Later diagnostics were designed after seeing earlier results. They cannot turn an earlier failure into a pass. The [cost record](costs.json) reconstructs this round from archived usage and reservations.

Earlier work includes the [collection and data audits](../../docs/v05/overview.md), [design knowledge pilot](../design_knowledge/README.md) and [decision studies](../decision_evidence/README.md). Those studies used different definitions of a hit, useful answer and verified outcome. Do not pool their scores.
