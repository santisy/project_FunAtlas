# Which evidence can the next question reuse?

Decision Lab reuses **complete observed action menus and terminal results** within one process, game build and deterministic reset. It rebuilds the search for each new loss. A fresh process starts empty. The earlier player's goal, the current priority and the evidence for an optimal choice have different roles. Only use observations with the same fixed terminal goal. Prior recommendations, reasoning and proof flags never seed the next answer.

## One example

In the Spoon puzzle, an earlier question revealed that `23124` wins. Later, the maker submits a previously untried loss, `23121`. Each digit is a button number. On the **fifth move**, pressing button 4 instead of button 1 reaches the known win. The supplied loss rules out zero changes, so one is optimal. The client with history proved this without a new replay. The client that forgot earlier observations took three. Both started each question with the same loss and could play up to 16 more rounds.

The [browser examples](integration.md) were selected after the outcome tables were available. A separate policy comparison below uses all the paths.

| Rule | Incoming loss | Extra replays starting fresh | Extra replays with history | What the earlier evidence did |
|---|---|---:|---:|---|
| Neighbors | 11211 | 12 | 12 | First question. Discovered 14211. |
| Neighbors | 12212 | 16, open | 13 | Reused an earlier win and exclusions. Two edits are necessary. |
| Neighbors | 14212 | 1 | 0 | The retained client had previously tried this loss. |
| Spoon | 13124 | 13 | 13 | First question. Discovered 23124. |
| Spoon | 21114 | 16, open | 15 | The earlier win still required ruling out every one-button repair. |
| Spoon | 23121 | 3 | 0 | Neither client had tried this loss. |

This required **126 full plays** in four offline Chromium sessions. A separate stdio process received each menu, actual controls and an ending, one complete run at a time. A real client reread the last answer, withdrew the series, then verified it could no longer obtain the first proof. [Inputs and replies](../evidence/series-browser.json) · [Independent checks](verify.py) · [Offline client](walkthrough.py)

## Full sequential comparison

The [plan](plan.md) fixed the order rule, endpoints, comparison, budgets and exclusions after the single-loss study. Feed all 3,020 terminal sequences in four recorded scenarios to each method once, in the same hashed order. Include all 494 wins as incoming observations. Start both methods empty every 32 incoming runs, including final short blocks. On each loss let the two methods use the same [search policy](../probes/README.md) independently. Supply only already observed histories within the block to the retained method. Count extra replays until the selected objective is proved or 16 attempts have been spent. The goal, button policy and stopping rule are identical. No unseen state, future request or withheld game function is available to the policy. The evaluator has the full outcome tables.

The primary analysis excludes incoming losses previously tried as a probe by **either** arm in this block. The evaluator alone tracks this subset. The two priorities explore different paths, so they have different subsets. Costs still count earlier work, including attempts that never established a proof.

The two proof columns count losses for which the method verified the best possible repair under the stated priority. The last column gives the difference in success rates in percentage points.

| Priority | Incoming group | Losses | Proofs starting fresh | Proofs with history | Gain in percentage points |
|---|---|---:|---:|---:|---:|
| Fewest edits | New to both | 2,103 | 1,075 | 1,405 | +15.69 |
| Latest possible change | New to both | 2,112 | 1,033 | 1,223 | +9.00 |
| Fewest edits | All | 2,526 | 1,211 | 1,687 | +18.84 |
| Latest possible change | All | 2,526 | 1,131 | 1,497 | +14.49 |

Across the entire primary stream, the fewest-edits method required **30,668 → 26,689** total plays, latest change **31,300 → 27,953**. The totals include the incoming 3,020. History supplied an immediate proof on 241 and 195 losses respectively, including 195 and 36 new to both. Witness counts including previously known wins reached 2,405 and 2,384. A witness may still fail to establish optimality. None of the previously proved cases regressed at 16 in this comparison. These counts have extensive shared histories. No test of statistical independence, player learning, autonomous tool adoption or enjoyment is implied.

| Rule | New losses for fewest | Proofs without → with | New losses for latest | Proofs without → with |
|---|---:|---:|---:|---:|
| Sky Post +5 | 275 | 271 → 274 | 269 | 266 → 267 |
| Sky Post +6 | 236 | 236 → 236 | 237 | 237 → 237 |
| Neighbors | 789 | 280 → 428 | 794 | 240 → 334 |
| Spoon | 803 | 288 → 467 | 812 | 290 → 385 |

Almost all the difference comes from the two noodle puzzles. On all losses in positions 1–8 of a block the gains were 45 and 31. In positions 25–32 they were 195 and 181. The groups have different compositions. Two alternate orders 1703 and 1704 yielded +15.07 and +15.31 points for fewest, +8.27 and +9.61 for latest, on their own new subsets. See [all six streams](../evidence/repeat-questions.json) for coverage by game, 0, 4, 8 and 16 extra starts, block position, per-loss outcomes, prior observations reused and trace digests. [Reconciliation](reconcile.py) matched the in-process series handler on 18,120 incoming runs plus 146,149 extra observations across all six streams. Those numbers describe reference replay work, separate from the 126 browser plays.

See [minimal supporting recordings](../certificates/README.md) for a standalone verifier, old claims after a rule change and a way to inspect which of the earlier observations actually justify a repair.

### Processing cost

Retaining a history also costs CPU. Each new loss rebuilds its own rankings. The [timing test](cpu.md) excludes actual game execution and SDK transport. Median CPU time over the full primary order in three repeats of the search alone went from 1.23 to 8.77 seconds for fewest and 0.88 to 7.10 for latest. Peak retained histories had 464 and 456 distinct endings respectively. Median additional CPU time divided by saved plays was **1.89 ms** and **1.86 ms** per play, measured on this Linux host with Python 3.13.5. For a very cheap simulator the added CPU may outweigh saved starts. These are [local timings](../evidence/repeat-cost.json), with no production latency estimate. They do not include a generation model.

### Changed versions can reverse findings

We deliberately compared identical button labels across incompatible scenarios without using the results as inputs. Of 30 wins in Spoon, **29 lose** under Neighbors. On the 965 paths losing in both, the latest change differs on 828 and the minimum edit count on 518. Switching between the +5 and +6 openings in *Sky Post* changes whether the player reaches the goal on 220 of 486 paths. Of 198 wins on +5, 91 fail on +6. Rule identity, reset and goal are part of each conclusion. Slots can correspond to different actions across versions.

## Use the optional MCP profile

```sh
python -m research.decision_evidence.memory.walkthrough
python -m research.decision_evidence.lab --linked --series
```

The first command launches its own server and repeats the observations. The second starts the 15-tool server over stdio. See [the setup guide](../lab/README.md). After `set_design_brief`, use `manage_playtest_series` with one `request` object. Include the current `revision` and exact `scope` on every call.

* Scope includes `build_sha256` of the actual game, `reset_sha256` of the reset specification including seed, controls and rule options, a short `reset` label and a fixed `goal`. Take the digests from the project, never from a guessed value.
* For `action=observe` supply the same `run` as in the [single-run client](../probes/README.md), including the SHA-256 `artifact` of one complete recording. A series only accepts replay references. For the first run of each question include `start` with `priority` and `extra_runs`. While the reply says `next`, use the returned prefix and try the original suffix. Report the real play with no `start`. Every write after the first uses `previous` equal to the last outer `head`. The inner trial receipt is distinct.
* For `action=read` provide the one-based `question` number or omit it for the last question. Reread before acting. An earlier report preserves what was known at its own stop, including missing proofs. A later run can supply new evidence for a fresh question.
* Use `action=withdraw` with a short `concern` code and `previous` to invalidate all the series answers. A conflict in a menu, measured outcome, terminal boundary or recording identity also withdraws the series. Unconfirmed control, incomplete menus and unknown measurements fail closed. Old scope or receipt mismatches reject the write. A different build, starting state or goal requires a new brief. Limit 32 questions, up to 63 additional runs each. The shared search limits still apply.
* The caller is responsible for authenticating recordings and specifying every relevant rule. A false declaration can yield invalid advice. The ledger is private to this process. Replacing the brief or closing the process discards it. The public atlas and the model's parameters stay unchanged.

The [two-client guard check](../evidence/series-guards.json) has 32 MCP requests, including 21 deliberate errors. After a valid proof, a copy of an earlier observation with the opposite terminal result withdrew both answers. A second client and a replacement brief each lacked the saved winning path.

## Reconstruct

```sh
python -m research.decision_evidence.memory.stream
python -m research.decision_evidence.memory.reconcile
python -m research.decision_evidence.memory.acceptance
python -m research.decision_evidence.memory.cpu
```

The last command prints new timings. It checks proof and cost counts. Timings are expected to vary. To repeat the physical browser controls in the full checkout, prepare [the pinned game](../timing/README.md) and Playwright, then run `python -m research.decision_evidence.memory.walkthrough --live`. The stage supplies only 227 Python runtime modules to the local server. It runs on the same host in a temporary directory without the private archive or model credentials.
