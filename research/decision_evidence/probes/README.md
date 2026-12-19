# What can one more replay establish?

A maker has a losing run and access to the same reset. The maker can replay a proposed sequence in a browser. FunAtlas asks for **one more observation** and explains what is still possible. This is a black-box test of a deterministic decision. No model, complete game tree or access to the game program is required by the server.

## Try a question

Use the [local setup](../lab/README.md) and run from the package root. These clients launch a temporary stdio server. They use recorded game menus to play the next sequence. To use a real game, supply a driver that reports its actual observations.

```sh
python -m research.decision_evidence.probes.walkthrough --game neighbors --path 11211 --priority fewest --budget 16
python -m research.decision_evidence.probes.walkthrough --game neighbors --path 11211 --priority latest --budget 32
python -m research.decision_evidence.probes.walkthrough --game spoon --path 22111 --priority latest --budget 32 --json
```

For the same Neighbors loss, changing the second button gives **14211** after 12 extra attempts. One change suffices. Keeping as much of the opening as possible gives **11313** after 26. The first change can wait until move three, but the fifth move changes too. Those answers depend on which question the maker asks. Both concern button labels. Replaying the same button on a different turn can cost a different resource or affect a different character.

### Call the tool

Start `python -m research.decision_evidence.lab --linked --probe`. This profile includes the earlier playtest tools. First supply the project, build, exact question and constraints to `set_design_brief`. For `plan_playtest_replay`, send the following under the `request` argument. Replace the revision with the returned digest. This example is a tiny invented decision.

```json
{
  "revision": "REPLACE_WITH_CURRENT_REVISION",
  "case": "opening",
  "priority": "latest",
  "setup": {
    "reset": "round-one",
    "origin": "hypothetical",
    "extra_runs": 4,
    "goal": {"field": "won", "op": "eq", "value": true}
  },
  "run": {
    "reset": "round-one",
    "control": "player",
    "deterministic": true,
    "complete_menus": true,
    "ended": true,
    "menus": [["a","b"], ["a","b"]],
    "path": ["a","b"],
    "terminal": {"won": false}
  }
}
```

The first reply proposes `["a","a"]`. To report the next run, omit `setup`, supply `previous` equal to the last receipt and replace `run` with the actual menus, actions and ending. Keep revision, case and priority. If this alternative wins, the last decision can repair the loss, one change is enough, and the first question is settled. The solver has learned nothing about changing the first move. See [recorded requests and replies](../evidence/mcp-probes.json).

* A menu precedes each input, including the first. Use stable names. Reset exactly, force `next_run.prefix`, and try the original suffix in the same positions where still legal. Use the first legal label in lexical order as fallback. Stop at the real ending. Report what happened, including mistakes or duplicates. Every complete additional run consumes a unit of budget.
* `setup.origin` accepts `hypothetical`, `maker_report` or `replay_reference`. Only the last requires `run.artifact`, a SHA-256 of a recording. A digest binds a declaration. The process cannot authenticate the caller or detect an option consistently left out. Include ordered quantities as integers with explicit units. The terminal goal must be fixed.
* `confirmed` applies to the named goal. Each of `latest` and `fewest` has its own `proven` field and witness. A win without a proof shows a feasible solution. The `bound` can be useful even with no witness. Any win must diverge by the stated move, and change at least the stated number of positions. The suffix of a different length contributes its unmatched positions to that count. There is no alignment or insertion search.
* `already_won` needs no repair. `no_win` requires exhausting every branch. `budget_exhausted` leaves the optimum unknown. Stop for unconfirmed control, an incomplete measurement, inconsistency or a limit. A contradiction withdraws earlier claims for the case. A new brief clears all cases. The server allows four cases per revision, 2,047 extra runs per case, 24 actions per menu, 24 steps and 16,384 known or open positions per case. The separate [series tool](../memory/README.md) supports reuse across questions.
* Recordings remain local to this process. A request never supplies executable code or an arbitrary file location. A deterministic reset, complete controls throughout and player control are necessary premises. A hidden draw, timer, opponent or unstable seed can defeat a claimed proof.

## The comparison

The [plan](plan.md) preceded the budget computation. It followed inspection of the underlying outcomes. The two small games and their rules were known. All 2,526 losing paths count. Each search starts empty except for the supplied loss and its menus. A simulator reveals only menus reached and a success flag at the end. The independent grading code can inspect the whole recorded table. The [receipts](../evidence/probe-costs.json) contain per-loss budgets, digests of attempted actions and examples, plus all thresholds.

| Order of exploration | Any win at 16 | Latest first change proved | Minimum edits proved |
|---|---:|---:|---:|
| Latest first | 1,131 | 1,131 | 933 |
| Fewest first | 1,211 | 933 | 1,211 |
| Button order | 1,532 | 38 | 52 |
| Random 1702 | 1,298 | 350 | 469 |
| Random 1703 | 1,512 | 271 | 412 |
| Random 1704 | 1,183 | 321 | 456 |

For button order, all 994 Neighbors losses and zero Spoon losses reached a win at 16. The order happens to favor an early winning route in one puzzle. By 32 extra plays it had found a win on every task but proved just 97 timing answers and 112 minimum edits. The three random seeds choose unseen edges uniformly, then choose new actions uniformly. Their terminal distribution can be nonuniform. All approaches apply identical proof checks.

| Scenario | Losses | Latest first at 16 | Fewest first at 16 | No common optimum |
|---|---:|---:|---:|---:|
| Sky Post +5 | 288 | 285 | 284 | 56 |
| Sky Post +6 | 250 | 250 | 250 | 37 |
| Neighbors | 994 | 268 | 331 | 222 |
| Spoon | 994 | 328 | 346 | 165 |
| Total | 2,526 | 1,131 | 1,211 | 480 |

There were 1,170 one-button repairs and 928 that could be made at the latest possible point. Some objectives are incompatible even when one button would never suffice. The count of 480 compares each loss with all wins. The comparison continues past a proof of the primary goal to allow the other measurement. The interactive client stops once its own criterion is established.

### How proof works

Keep every minimal unseen action on a menu already reached. These prefixes cover all continuations still untested. Once a branch differs from the loss, its first changed position is fixed. The count of edits already made can only increase. For a witnessed win, compare the chosen objective with the most favorable bound over all unseen prefixes. Only that objective is certified when no prefix can beat it. Tied solutions can still exist. [Implementation](explore.py) · [Direct checker](oracle.py) · [Simulation](assay.py)

The full timing search used 96,629 extra plays, median 20, p90 102, maximum 226. Across separate questions at least 59,742 were necessary under the unrestricted black-box assumptions in the plan. The minimum-edit search used 80,459, median 18, p90 75, maximum 214. Exhaustive independent traversal would use 2,294,654 additional plays. This last figure counts replaying the same table from scratch for every question. It is an expensive upper bound. Results change when a project can [reuse earlier plays](../memory/README.md).

## What actually ran

Four preselected Chromium sessions started at **22111**, one per puzzle and priority. **None found a win** within 32 extra plays. All four closed all 16 endings below 221. The full archive places the boundary one move earlier for Spoon. The partial replay did not know that yet. The [selected supplement](extension.md) added four sessions. Neighbors 11211 took 26 for timing and 12 for edits. Spoon 13124 took 13 to prove a one-button repair and ran out of budget for timing. Three of the four supplemental questions reached proof. Across all eight sessions the [log](../evidence/probe-browser.json) has 219 actual complete browser plays and 227 MCP calls, including the briefs.

A driver used ordinary keys and visible controls, with network disabled. The temporary server workspace held only 224 imported Python modules, with no example tables, project data or model credentials supplied. This stages a minimal workspace on the same host. It is not an OS security boundary. A second client replayed the calls. A separate 23-call test contains 13 intentional rejections. [Generated checks](../evidence/probe-stress.json) covered 1,024 small trees, 661 with unequal path lengths, 14,078 reports and 1,024 held incomplete measurements. All 494 original wins also returned the expected status. These exercises involve scripted drivers. They do not measure independent agent adoption, bug freedom, real player behavior or whether a hint improves the game.

```sh
python -m research.decision_evidence.probes.assay
python -m research.decision_evidence.probes.stress
python -m research.decision_evidence.probes.acceptance
```

For a fresh browser replay only, follow the [full repository setup](../timing/README.md) to build the pinned one-round HTML and configure Playwright. Run `python -m research.decision_evidence.probes.live`. The portable archive replays the recorded exchanges without game assets.
