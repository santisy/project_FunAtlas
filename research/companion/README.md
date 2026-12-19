# What can a game maker check?

FunAtlas helps an agent look up examples and test a change in its own build. A useful reference can be quite small. In one puzzle a player described restarting after a wrong input. Did they use undo, or did they want an undo button? A plausible answer from memory can reverse that distinction.

[Read the results](findings.md) · [Inspect a source](quality.md) · [Connect an agent](../../scripts/companion/README.md) · [Play Honey Hop](../../scripts/companion/demo/README.md) · [Reproduce the checks](validation.md)

## Follow a decision

| Start with a question | What you can inspect | A boundary worth keeping |
| --- | --- | --- |
| What decisions remain after the game automates a chore? | [Design questions](../../scripts/companion/tradeoffs.json), [counts](census.json) and [two accounts from one game](example.json) | A conflict can reflect differences in farms, builds or player goals. |
| What if the example assumes more fields than my game has? | [Two recorded requests and an objection](example-receipts.json), [review and revision rules](engine.md) | An objection can change this search. Publishing a change requires its own source and review. |
| Can a player still win after this choice? | [Browser observations and last recoverable moves](playtest.md), [repeatable losses](recovery.json) | A confirmed counterexample can rule out *impossible*. An unexplored branch leaves the question open. |
| Does the evidence improve a maker's output? | [One matched pair of game makers](maker/README.md), [model comparisons](findings.md) | A different decision and a different game do not establish a better player experience. |

## Read the evidence yourself

Run from the checkout. The first command writes a self-contained HTML file with 480 assignments. The second checks both saved farm requests offline. Neither needs a provider account.

```sh
uv run --frozen python -m research.companion.explorer
uv run --frozen python -m research.companion.example
```

Open `dist/FunAtlas-Experiments.html`. Under **Player accounts**, search for `puzzle-13`. Under **Design advice**, filter for cases where the model alone was preferred. Under **Analogies**, inspect a reply that failed the original parser. Each arm keeps its own references and original response. The prompts, assignments and hashes are in the study archives.

## Test design

| Study | Before the run | What happened |
| --- | --- | --- |
| Specific change and open design tasks | [Plan](plan.md) · [Assignments](assignment.json) · [Scoring](scoring.md) | [Results](results.json) · [Interrupted votes](interrupted.json) · [Verification](verification.json) · [After removal](withdrawal.json) |
| A recorded player response | [Follow-up plan](conditional-plan.md) | [Results](player-results.json) · [Masked error check](reading.md) |
| Find a precedent without naming a game | [Plan](examples-plan.md) · [Recheck plan](recheck-plan.md) | [Results](examples-results.json) · [Recheck](recheck-results.json) |
| Write an analogy with a local test | [Plan](comparison-plan.md) | [Results](comparison-results.json) · [Missing grades](sensitivity.json) |
| Two isolated makers | [Matched setup](maker/plan.md) | [Tools and build outcomes](maker/results.json) · [Controls and layout](maker/interface.json) |
| Diagnose a loss on a fixed budget | [Follow-up plan](recovery-plan.md) | [Exhaustive comparisons](recovery.json) · [Browser check](recovery-browser.json) |

The model tests measure different tasks. Each set has its own denominator. The original decision rules cover the specific change and open design comparisons. Later diagnostics were designed after seeing earlier results. They cannot turn an earlier failure into a pass. The [cost record](costs.json) reconstructs this round from archived usage and reservations.

Earlier work includes the [collection and data audits](../../docs/v05/overview.md), [design knowledge experiments](../design_knowledge/README.md) and [decision studies](../decision_evidence/README.md). Those studies used different definitions of a hit, useful answer and verified outcome. Do not pool their scores.
