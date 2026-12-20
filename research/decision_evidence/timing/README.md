# When could a maker still have helped?

A hint on the last move comes too late if the player lost their last chance to win two moves earlier. The tool finds the **last decision where a different input could still lead to a win**, checks the progress cue and tests a proposed breakdown of the goal. It works with named controls and observed states. It has no game-specific definition of what counts as a good choice.

## Try an observed run

In the [locked environment](../START-HERE.md), use the root containing `pyproject.toml`.

```sh
python -m research.decision_evidence.timing.walkthrough
python -m research.decision_evidence.timing.walkthrough --game neighbors --path 22111 --horizon 2
python -m research.decision_evidence.timing.walkthrough --game spoon --path 22111
python -m research.decision_evidence.timing.walkthrough --game sky-5 --path 112111 --json
```

The [client](walkthrough.py) starts a clean local MCP process, pins the question and build, submits a recorded tree, asks about the chosen sequence and verifies the returned win in a second call when applicable. It defaults to the neighbor example. Buttons are one-based. The Noodle Club recordings take five presses, the Sky Post recordings six including a free card selection. The HTML report lets a reader change any button without installing the client.

## A false lead on move three

In the **Neighbors** version of *Midnight Noodle Club*, Miso takes the chosen ingredient and Nori gets the ingredient immediately to its right, wrapping from card 4 to card 1. Those ingredients swap positions for the next move. For example, if card 2 holds Egg and card 3 holds Chili, picking card 2 leaves Chili on card 2 and Egg on card 3. After `2–2`, Miso still needs two Eggs and Chili. Nori needs Fish cake and Chili. The two cats have received three requested items in total. The table counts one point of credit per requested item served.

| Third button | For Miso | For Nori | Credit after move | Wins out of 16 endings |
|---|---|---|---:|---:|
| 1 | Egg | Fish cake | 5 | 0 |
| 2 | Fish cake, extra | Scallion, extra | 3 | 0 |
| 3 | Scallion, extra | Chili | 4 | 0 |
| 4 | Chili | Egg, extra | 4 | 1 |

On `2–2–1`, `2–2–1–2–4` can finish Miso's order and `2–2–1–1–3` can finish Nori's. All 16 endings fail the joint order. On `2–2–4`, `2–2–4–4–1` still wins. Replacing only the third button in `2–2–1–1–1` yields `2–2–4–1–1` and still loses. Repeating a button number can serve a different dish.

In the spoon variant, button 2 initially serves Egg to Miso and the spoon's Broth to Nori. Egg goes onto the spoon. Broth takes Egg's place on card 2. Now pressing any button gives one match, yet pressing 2 again makes Nori impossible to finish, across all 64 endings. The last chance for the same `2–2–1–1–1` has moved to **move two**.

**Proposed question for a player before the next move**

> “If you pick this card, which cat gets the Chili? Where will the Chili be on the next turn?”

Compare predictions from the same position with and without a preview. The replay identifies a position worth testing. We did not collect predictions or preferences from people.

## Counts and timing

The [protocol](plan.md) predates the new census. Both puzzles and some earlier observations were already known. Sky Post uses the previous browser captures with weather 733. Each row is a fixed finite scenario. Count once per terminal sequence. Each loss belongs to the first input leaving zero wins. For example, **Move 2** counts complete losing sequences for which the second press first made victory impossible. The last column counts losses repairable at the last possible moment while keeping every later button number.

| Scenario | Wins | Losses | Move 1 | 2 | 3 | 4 | 5 | 6 | Single change |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Spoon | 30 | 994 | 0 | 320 | 368 | 216 | 90 | — | 258 |
| Neighbors | 30 | 994 | 0 | 384 | 368 | 152 | 90 | — | 237 |
| Sky +5 | 198 | 288 | 0 | 0 | 0 | 36 | 123 | 129 | 227 |
| Sky +6 | 236 | 250 | 0 | 0 | 0 | 0 | 93 | 157 | 206 |

A second unit is the **distinct failing input with its preceding history**. A loss on move two can be shared by 64 terminal sequences. The counts below use this unit first, then terminal sequences in parentheses. The [supplement](conditions.md) followed discovery of the neighbor example and preceded the counts. It is exploratory.

| Which orders became impossible? | Spoon | Neighbors |
|---|---:|---:|
| Only together, each still feasible | 33 (384) | 24 (492) |
| Miso, even on its own | 18 (18) | 28 (154) |
| Nori, even on its own | 97 (532) | 28 (154) |
| Neither individually feasible | 24 (60) | 77 (194) |
| All first closures | 172 (994) | 157 (994) |

There is no assumption that players choose uniformly. These counts cannot establish how often people will encounter a specific situation.

## How far ahead does the score look?

The score counts requested items served in *Midnight Noodle Club* and distance traveled in *Sky Post*. A live move has at least one winning continuation. A closed move has none. Among positions with both kinds, a leading score can favor only closed moves or tie a live and a closed move. The next table counts positions once per history. The values within a cell correspond in order to horizons 1 through the final possible input. For horizon h the score is the best attainable value **after h inputs**, including the current move, stopping at any earlier terminal. No conclusion relies on every player finding that best continuation.

| Scenario | Mixed menus | Only closed leaders | Mixed leading tie | Any tie across live and closed | Wins / losses if always maximizing, all ties |
|---|---:|---|---|---|---|
| Spoon | 66 | 0, 0, 0, 0, 0 | 15, 0, 0, 0, 0 | 15, 9, 0, 0, 0 | 30/78, 12/0, 30/0, 30/0, 30/0 |
| Neighbors | 60 | 2, 0, 0, 0, 0 | 0, 2, 2, 0, 0 | 11, 6, 2, 0, 0 | 10/0, 17/0, 21/0, 24/0, 30/0 |
| Sky +5 | 117 | 5, 0, 0, 0, 0, 0 | 0, 0, 0, 0, 0, 0 | 12, 0, 0, 0, 0, 0 | 2/0, 1/0, 1/0, 5/0, 5/0, 5/0 |
| Sky +6 | 114 | 1, 0, 0, 0, 0, 0 | 9, 0, 0, 0, 0, 0 | 11, 0, 0, 0, 0, 0 | 4/2, 2/0, 4/0, 3/0, 3/0, 2/0 |

Two steps keep a win available for **every** leading button in the spoon example across all mixed positions. Always maximizing the two-step score from the start preserves just 12 of 30 wins. For Neighbors, all immediate leaders lose at `22` and `44`. Neither position is reached by always maximizing immediate credit from the initial menu. Studying only those ten greedy wins would hide both failures. The falling count of score-maximizing flight wins at longer horizons also warns against treating a target of 22 km as a demand for the greatest possible distance.

The first immediate-score witnesses by depth and button order are below. The column of numbers gives progress after each offered button in its menu order. The final two columns distinguish an intervention on the witness from the earliest closing move observed anywhere.

| Scenario | History | Progress | Win still possible via | Example win | Earliest loss example → alternative |
|---|---|---|---|---|---|
| Spoon | 2 | 3, 3, 3, 3 | 1, 3, 4 | 21234 | 13111 → 11234 |
| Neighbors | 22 | 5, 3, 4, 4 | 4 | 22441 | 21111 → 22441 |
| Sky +5 | 1223 | 16, 14, 14 | 2 | 122323 | 112111 → 112212 |
| Sky +6 | 3323 | 17, 14, 13 | 2 | 332323 | 111111 → 111131 |
| Sky +6, leading tie | 1121 | 15, 15, 14 | 2 | 112123 | Same build |

[Full table](../evidence/timing.json) · [Conflicts and omission witnesses](../evidence/conflicts.json) · [Captured tool calls](../evidence/mcp-timing.json)

## Use the maker's own data

Start the [local MCP profile](../lab/README.md) with `--linked --timing`. Register a brief and an `analyze_decision_paths` tree for that revision. Then call `diagnose_playtest_loss` with the following structure. Replace both placeholders with the actual server responses. The submitted menus define the control labels. No game files, code or paths are loaded from parameters.

```json
{
  "attempt": {
    "revision": "BRIEF_REVISION",
    "tree": "TREE_RECEIPT",
    "path": ["card2", "card2", "card1", "card1", "card1"],
    "control": "player",
    "horizon": 1,
    "requirements": [
      {"name": "miso", "test": {"field": "miso", "op": "eq", "value": {"value": 0, "unit": "items"}}},
      {"name": "nori", "test": {"field": "nori", "op": "eq", "value": {"value": 0, "unit": "items"}}}
    ]
  }
}
```

The full report requires a complete tree with deterministic actions in a single scenario controlled by the player. Unknown control, chance or an adversary withholds it. Include a fixed terminal goal and optionally a signal for progress. Distinguish `success`, `closed_at_start`, `last_chance`, `incomplete` and `unconfirmed_control`. Missing progress data can prevent ranking while leaving timing supported. Every suggestion concerns the supplied tree and build. Do not equate a model of a game with measured gameplay.

Up to eight named conditions may represent a proposed decomposition. The tool first checks their conjunction against every terminal goal bit. Missing data or a contradiction yields a separate result and no explanation. Within the closed branch, each observed set of satisfied conditions supports every subset. The [algorithm](limits.py) keeps a real witness when propagating this fact. An infeasible set is inclusion-minimal when removing any member makes the remainder feasible. Each `without` entry indexes a demonstrated path in `examples` starting at zero. This explains incompatibility in the submitted data. It cannot identify the underlying design error. Agreement on observed outcomes alone never identifies a unique causal mechanism.

## Reproduce and challenge

The [driver](record.cjs) used the checked one-round release with SHA-256 `0e00a7af2cfc558449aeef2c26bcaeb118dd7d63bc8ae6fac0ae19dd66846cfa`. It selected by mechanic irrespective of A/B assignment and used normal keyboard inputs, Replay and visible output in an offline context. No game internals, ballot, votes or server requests. No tutorial effectiveness test. Chromium 160.0.8195.19 produced 1,365 distinct histories including 341 menus per rule, with 4,779 repeat observations per rule and no disagreements. The [parser](capture.py) checks actual ticket changes against previews for 5,456 recipient transitions and 680 next menus across both puzzles. Text ticks alone were inadequate for Neighbors. Its accessible order labels list the outstanding items. Spoon supplies item ticks in the displayed order. The parser rejects inconsistent labels.

WebKit 27.2 reproduced the same 36 observed states per rule on eight fixed losing sequences. A separate run checked all 30 known winning sequences per rule selected from Chromium, covering 97 and 92 states respectively. These sets overlap. The second browser is a compatibility check only. The initial WebKit launch required its Linux runtime libraries and the browser path supplied by Playwright.

Use the [public replay](../START-HERE.md) for the census without a browser. With the locked environment, run the independent cross-checks below.

```sh
python -m research.decision_evidence.timing.verify
python -m research.decision_evidence.timing.stress
python -m research.decision_evidence.timing.acceptance
python -m pytest -q research/decision_evidence/timing
```

[Direct enumeration](oracle.py) derives the latest divergence by comparing each lost path to every win. The [runtime check](../evidence/timing-traces.json) covers all 3,020 recorded endings, 2,526 losses, 6,374 progress rankings and 329 distinct first closures in the two noodle puzzles. [Generated checks](../evidence/timing-stress.json) cover 768 trees, 4,448 forecasts, 5,352 condition sets and 14,174 minimal conflicts. All 768 damaged submissions withheld timing. The stdio test includes 23 calls and seven intentional rejections, plus structured refusals for unsupported evidence. An incomplete tree missing the single `22441` win returned a request for that observation. The tool did not declare the branch lost.

Fresh browser capture needs the pinned full repository and [Playwright setup](../viewer/README.md) with Chromium and WebKit. These commands are optional and use the ignored work directory. The capture is write-once. Preserve existing files and use a fresh checkout for a new study.

```sh
OUT=.cache/work/decision_evidence/timing
mkdir -p "$OUT"
python -m scripts.studio.diner_site --quick --out "$OUT/noodle.html"
DRIVER=research/decision_evidence/timing/record.cjs
node "$DRIVER"
node "$DRIVER" --webkit
node "$DRIVER" --webkit --victories
python -m research.decision_evidence.timing.freeze
```
