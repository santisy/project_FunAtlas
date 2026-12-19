# How much of a game needs to be replayed?

**Local diagnostic plan, 17 December 2026.** The loss tables, leading progress cases and 22111 example are known. They were used to pose this study. No budget comparison or distribution of minimum positional changes has yet been computed. The objective is a useful maker tool on a narrow, checkable class of decisions. There is no held-out task, model training, broad engine comparison or independent preference label.

[Shen et al.](https://arxiv.org/abs/2610.17633) estimate recoverability from intermediate states in agent trajectories. [Ma et al.](https://arxiv.org/abs/2512.06749) test proposed interventions by checking subsequent results. The application here is different. We observe deterministic actions available to a player and reset to a fixed start. We seek a demonstrated alternative and, when possible, **a proof that unseen continuations cannot improve the claimed bound**. We will not estimate a success probability or infer a single causal mistake.

## Questions

1. After a failed run, how late could a player first act differently and still win? A witness sharing the longest possible prefix answers this. All paths sharing one more original move must lose.
2. How few button positions need to change? Count indexed substitutions and unmatched positions at the end of a longer sequence. No realignment or discount for matching a control one turn later. One changed input can have many downstream effects. This is an edit count on labels, unrelated to player or developer effort.
3. When do the two criteria have no common best answer? Report both on every route and the number of losses where any one-button recovery exists compared with a one-button recovery at the latest recoverable move. A minimal edit could be earlier than a late rescue.

## What the searcher may see

Use all 2,526 losing endings in the four existing browser tables. Check responses to the 494 wins separately. Each task starts with one completed input sequence, the full legal control list visible before each choice, and the goal result at the end. Use stable slot labels. The proposer receives no other information. No card descriptions, progress values, game identity, hidden score function, unseen branch lengths or remaining wins. A simulator executes subsequent requests against observed histories. Permit the simulator to see only the current menu until a terminal result. No source inspection, network or inference. Repeated prefixes must agree with the observations. The scoring program may use the full table after search.

Every returned run is complete and charged even if it loses. Count additional complete runs beyond the supplied one. A query may commit only to a previously observed prefix and one unseen action on a known legal menu. When the remaining controls are unknown, attempt the old suffix by position if possible, otherwise the first legal label in stable order. No save states. No implicit tests of menu entries that have merely been displayed. Search observations do not cross tasks.

## Comparisons fixed before measurement

* **Latest first.** Among branches still open, prefer the longest shared prefix with the original, then fewer changes already made. This should be good for proving timing. It can delay finding any win.
* **Fewest first.** Minimize the number of changes already incurred, then prefer the longest shared prefix. This should find small changes early. It may be slow to prove a late boundary.
* **Ordered enumeration.** Visit the first lexicographic unobserved path, completing unknown suffixes with the first available control. Skip the observed run.
* **Shuffled search.** Select a uniformly random open edge among all minimal unobserved children in stable sorted order, then sample uniformly at each new menu. Use seeds 1702, 1703 and 1704 separately, resetting per task. A random open edge is not a uniform draw over terminal states. Report all seeds.

Use lexicographic action order for final ties. Count coverage after 0, 1, 4, 8, 16, 32 and 64 extra runs. Highlight 16 for a small replay budget of 80 to 96 extra inputs. Report all scenarios separately. Count a witnessed win, exact latest first change, and exact fewest changed buttons as three separate endpoints. Use the same proof logic for all strategies. Keep probing up to the checkpoint for the other objectives when needed. For the proposed policies also measure costs to prove their **own** objective, including long tails beyond 64. Compare with exhaustive replay and the lower bound for proving timing. At a first closed prefix with n ending paths and the rest of the world treated as an arbitrary black box, one loss was supplied. At least n−1 more failed terminals below the prefix and a win sharing its parent are necessary. The lower bound counts additional runs and assumes no knowledge of the game program or equivalence of states.

Use counts, medians, nearest-rank p90, maxima and totals. No significance claims on shared histories. Verify every positive report against exhaustive outcomes. No budget with unanswered cases can establish impossibility. A single contradictory result, fabricated continuation or false claim of optimality blocks adoption. A search strategy is useful if it produces more verified answers for its own criterion at a given replay budget. A trade-off or regression remains visible.

## Adversarial checks

The proposed application accepts a caller's declarations of player control, deterministic fixed reset and complete observed menus. If these are unknown or contradict the observations there is no proof. A caller can omit a legal move consistently. No recording can exclude that possibility without an independent menu source. Restrict all conclusions accordingly. Preserve the revision and provenance. Do not interpret an unsupported or missing terminal condition as a loss.

Cross-check challenging small trees of varying depths, nonuniform action sets, ties and unknown outcomes with a separately implemented direct enumeration. Include stale revisions, shifted menus, changed terminal results, an impossible goal, a winning original, session separation, omitted measurements and exhaustion. Test opt-in MCP calls with minimal environment and no game access. Attempt a live offline black-box demonstration on the two fixed noodle puzzles from 22111, for both priorities, up to 32 extra runs each. No historical observation table may select an action during that demonstration. No voting or change to either build. Its known starting example is an integration test only.
