# Do the remaining moves change what the player can achieve?

A farm worker can preserve standing crops and leave two seed buttons available. Both buttons might produce exactly the same harvest. A designer could ask Decision Lab a more specific question.

> “If I remove one seed option, which harvests would become impossible?”

The designer supplies the possible endings and the outcomes that matter. The lab compares them and returns examples the designer can replay.

## A change of objective can reverse a conclusion

In this hypothetical example the order requires four baskets. Radishes produce four in two days. Each row gives a different possible harvest for squash. The source accounts that prompted the [farm test](../links/README.md) do not establish them.

| Squash harvest | Maximize produce and minimize time | Cap produce at four and minimize time | Maximize produce only | Minimize time only |
|---|---|---|---|---|
| Four in two days | Same | Same | Same | Same |
| Four in three days | Radish | Radish | Same | Radish |
| Six in three days | Trade-off | Radish | Squash | Radish |
| Unmeasured | Withhold | Withhold | Withhold | Withhold |

A crop name identifies the only plan with the best measured result. **Same** means the plans tie on the stated objectives. **Trade-off** means that one plan is faster and the other yields more. **Withhold** means the measurements are missing. If extra baskets disappear when the order is filled, counting the surplus would create a spurious trade-off. If players collect spare produce for the next order, this is a mechanism worth testing. **A maker has to supply that distinction.** See the [fixture](garden.py) and [two-client transcript](../evidence/mcp-outcomes.json).

## Ask the local server

Use the [MCP profile](../lab/README.md) with `--linked --outcomes` or `--linked --timing`. After `set_design_brief` and `analyze_decision_paths`, call `compare_plan_outcomes`. Replace the two placeholder strings with the current revision and tree receipt. Use only a fixed scenario with all remaining choices under player control.

```json
{
  "comparison": {
    "revision": "BRIEF_REVISION",
    "tree": "TREE_RECEIPT",
    "focus": [],
    "control": "player",
    "include": "goal",
    "objectives": [
      {"field": "harvest", "unit": "baskets", "prefer": "larger", "target": {"value": 4, "unit": "baskets"}},
      {"field": "elapsed", "unit": "days", "prefer": "smaller"}
    ]
  }
}
```

The focus can be any observed action path. The caller explicitly chooses `goal` to keep only endings satisfying the goal or `all` to include misses. Goal counts and paths remain available for both. One or two distinct integer measurements are allowed, each with a unit and a direction. Improvement beyond a target counts as a tie. For a smaller-is-better measure the target acts as a floor. Omit the target to count every improvement. Raw values stay in the witness.

An outcome is *efficient* if no other reachable outcome is at least as good on every objective and better on one. The *frontier* is the set of these efficient outcomes. Each row of measured values forms an outcome vector. We retain all ties and their owning actions. The [implementation](compare.py) sorts signed, capped values and sweeps a running best second coordinate for two objectives, taking O(k log k) for k unique outcome vectors. One objective requires a single best value. `lost_if_removed` counts efficient vectors supplied only by that move. The test removes **one move at a time**. A zero count can reflect several moves offering the same vector. Removing all such moves together could change the result.

* `no_eligible` and `one_eligible` describe how many moves have an eligible ending. A terminal or single-action menu has a separate status.
* `same_outcomes` means all qualifying moves have equal sets of measured vectors. `same_frontier` means they have different sets but each can reach every efficient vector. Path length, order, presentation and failure possibilities can still differ.
* `partial_cover` means some qualifying moves preserve the entire frontier and some sacrifice part. `split` means each move gives something up. With shared ownership, a split need not involve two individually indispensable moves.
* Unknown or chance/opponent control withholds the comparison. Unobserved branches anywhere in the declared tree withhold it too. Missing, incompatible or ill-typed measurements at an eligible terminal return a specific check. The caller supplies stable menus for the build. The four most recent trees live in the current process and expire on replacing the brief.

These are statements about the supplied terminal measurements. They cannot certify equivalent gameplay, player agency, difficulty, risk probabilities or a reason to delete a button.

## What survived the comparison

The [plan](plan.md) was written after seeing the flight tables and earlier progress and clarification results but before counting these trade-offs. The [eight Sky Post tables](../questions/README.md) share a game, histories and related builds. Two original tables at weather 733 also match independent browser observations. The remaining six have chart data only. The eight tables contain 1,976 decision histories with 5,856 immediate options in total. Each row below classifies the same 1,976 histories using different goals. **No move** means that no move leads to a qualifying ending, even if the controls still work.

| Test on eligible endings | No move | One move | Same outcomes | Same frontier | Partial cover | Split |
|---|---:|---:|---:|---:|---:|---:|
| Deliveries, more distance and fuel | 569 | 550 | 11 | 2 | 396 | 448 |
| Deliveries, distance capped at 22 and more fuel | 569 | 550 | 25 | 40 | 792 | 0 |
| Deliveries, distance alone | 569 | 550 | 62 | 14 | 781 | 0 |
| Deliveries, fuel alone | 569 | 550 | 25 | 40 | 792 | 0 |
| All, more distance and fuel | 0 | 0 | 0 | 0 | 615 | 1,361 |
| All, distance capped at 22 and more fuel | 0 | 0 | 0 | 11 | 880 | 1,085 |

Delivery at 22 km is the stated threshold. Rewarding extra distance and leftover fuel are assumptions. The 448 delivered splits include 442 cases where at least two moves each uniquely preserve an efficient outcome. In the first +5 browser run, press button 2. Express preserves 25 km and five fuel through `211321`. Sun Sail preserves 26 km and four fuel through `232312`. Neither vector is reachable through any other second button. A third move exists. If distance no longer matters beyond delivery, only fuel varies. Zero splits is a mathematical consequence of that question.

Counting every ending yields 1,361 splits. That includes 357 already unwinnable positions and 405 where a single move can preserve delivery. All 448 delivered splits persist. Another 151 appear among decisions with multiple viable moves. Of the 448, capping distance among deliveries moves 433 to partial cover, 12 to same frontier and three to same outcomes. The [census](../evidence/outcomes.json) includes the other transitions, button-prefix rows and complete counts.

| Table or subset | 0 live | 1 live | 2 live | 3 live | Different exposure¹ | Split, delivered | Split, all | Split, all capped |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Creation 1 · 733 | 57 | 57 | 69 | 64 | 20 | 78 | 174 | 133 |
| Creation 1 · 1991 | 65 | 58 | 62 | 62 | 20 | 62 | 134 | 98 |
| Creation 2 · 733 | 31 | 74 | 49 | 93 | 33 | 91 | 178 | 125 |
| Creation 2 · 1991 | 58 | 83 | 34 | 72 | 24 | 71 | 178 | 136 |
| Revision 1 · 733 | 87 | 70 | 47 | 43 | 11 | 39 | 141 | 110 |
| Revision 1 · 1991 | 91 | 58 | 56 | 42 | 14 | 38 | 138 | 109 |
| Revision 2 · 733 | 91 | 75 | 50 | 31 | 11 | 39 | 210 | 186 |
| Revision 2 · 1991 | 89 | 75 | 49 | 34 | 10 | 30 | 208 | 188 |
| All earlier inputs | 61 | 116 | 226 | 277 | 143 | 203 | 450 | 312 |
| Final input | 508 | 434 | 190 | 164 | 0 | 245 | 911 | 773 |

¹ A *live* move has at least one continuation that delivers the parcel. Among 857 decisions with multiple live moves, 143 have both a move that always delivers and a live move that can still fail. The other 714 have the same possible goal outcomes across all live moves. They can still have different counts. All 143 differences occur before the final input.

**A null result.** Under the planned distance-plus-fuel comparison, zero of the 11 decisions with identical delivered outcome sets had different failure exposure. A post hoc illustration using distance alone finds three such histories. In the +5 browser table after `1211`, Sun Sail and Balloon can each deliver at 23 km or 24 km. Sun Sail can also miss at 20 km via `121111`. Balloon always delivers. Fuel Stop always misses. Dropping failure evidence would make the first two look interchangeable. This example is separate from the planned pair of objectives.

## Reproduce

From the project root with the [locked environment](../START-HERE.md), run the following checks. The public replay independently reconstructs the aggregates.

```sh
python -m research.decision_evidence.outcomes.verify
python -m research.decision_evidence.outcomes.stress
python -m research.decision_evidence.outcomes.acceptance
python -m pytest -q research/decision_evidence/outcomes
```

The [direct oracle](oracle.py) compares every pair of outcomes and independently removes each action. The [verification](../evidence/outcome-traces.json) checks 11,856 comparisons, 35,136 removals and 86,120 witness fields against the runtime. [Stress tests](../evidence/outcome-stress.json) cover 1,024 generated scenarios, 2,048 permuted comparisons and 1,024 damaged inputs. The scripted stdio run has 40 calls across two clients with 11 deliberate rejections. These tests check correctness on their inputs. They do not evaluate how often an autonomous maker chooses appropriate objectives or uses the tool.
