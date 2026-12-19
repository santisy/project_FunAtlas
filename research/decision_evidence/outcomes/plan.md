# Do two buttons protect different outcomes?

**Exploratory plan, 17 December 2026.** The farm example already keeps two plant choices and a standing crop. The game charts, reported deliveries, visible fields and the earlier clarification results are known. This plan precedes looking at the distribution of terminal outcome sets and trade-offs. It uses existing public inputs. No new collection, model calls or learning. These games cannot serve as a generalization test.

## What the maker can ask

In a fixed scenario where the player controls all remaining choices, compare the terminal outcomes that can still be reached after each immediate move. The caller must declare control. Decline chance, uncertain or opponent continuations. Require a complete declared tree for this revision. Do not infer completion from an action list assembled from individually observed children. A player may never find the best continuation. No count estimates playing probabilities, preference, perceived agency or the value of a route's presentation.

Consider all endings or only those satisfying the submitted goal, as specified by the caller. For each eligible ending read one or two named, integer quantities with explicit units, directions and optional levels beyond which improvement does not count. Reject ambiguous definitions. Withhold on a missing, mistyped or incompatible required value and show where to look. Never replace a missing value with zero. No hidden weighting or estimate of utility. Preserve the goal, raw values, limiting levels and witnesses in the response.

A vector is efficient if no other reachable vector is at least as good on each objective and strictly better on one. Remove each immediate move in turn. Which efficient vectors become impossible? One route that attains a lost vector shows what the player could lose. A duplicate move can produce the same vector. Losing no vector after removing one move does not imply that all such moves can be removed together. See [Joshi, Lauffer and Seshia (2026)](https://arxiv.org/abs/2606.26397) on preserving multiple objectives in deterministic policies. The calculation here is exact finite enumeration, without estimating policies or training an agent.

Classify each decision in the following order.

1. Zero or one move has any eligible ending. In the latter case only one move can keep that goal reachable.
2. Two or more moves qualify and all qualifying moves lead to the same set of measured vectors. Different risks and path counts can still be present.
3. Those sets differ, but every qualifying move still gives access to every efficient vector.
4. Some qualifying moves cover the entire frontier and some do not.
5. **Split.** No single move retains the whole frontier. Count separately cases where at least two individual moves each supply a vector unavailable after any other move. Splits can occur even if every vector has several owners.

## Descriptive checks

Use all 247 decisions in each of the eight [pinned flight tables](../questions/plan.json). Count each action prefix once. They share history and come from a single game. Cross-check the two original 733 tables against the browser observations. Report raw action count, goal-preserving count and the five-way classification. The only established terminal goal in this example is delivery at 22 km or more. The remaining metrics are **designer questions**, including deliberately questionable rewards. The diagnostics will show how conclusions can change when they are imposed.

* First count menus where zero, one or more moves allow delivery. Among those with multiple live options, count where all qualifying moves have the same set of win and loss possibilities. A win and a guaranteed win have different meanings here.
* For **delivered** endings compare maximum distance and remaining fuel, both larger preferred. Count how often each class occurs. Repeat with distance capped at 22. Also repeat counting distance alone and fuel alone. The capped case must agree with fuel alone. A single objective cannot produce a split under this definition.
* For **all** endings maximize distance and fuel, then repeat with the same distance cap. Show separately splits with no surviving delivery, a single preserving choice and multiple preserving choices. Distinguish original versus revision, weather and final versus earlier moves. Cross-tabulate transitions from delivered-only to all endings and from uncapped to capped. Report null results. Do not cherry-pick the most favorable scoring scheme.
* When available, show the shortest first split with two exclusive witnesses under the delivered-only, uncapped pair in the first browser table, falling back to the second and then to the chart order. Also show a first example of identical projected results hiding a difference in delivery risk. Use increasing button prefix within a length. Supply exact one-based replay sequences.
* Keep the fictional farm example separate. Use at least an identical plan pair, a dominated plan, a real trade-off under two declared metrics, a target change and an unobserved branch. Test how the result changes when only one of the metrics matters. No prizes or numerical examples from this fixture estimate the source game's design.

## Falsification

An independent implementation will enumerate complete endings and compute dominance directly. Check every move removal, count, example path, cap and witness from the interface against these results. Stress with at least 512 generated scenarios in mixed units and directions. Include duplicates, missing actions, type swaps, absent values, ties, negative amounts, shared ownership without an exclusive move, one and zero eligible choices, descendants outside a focus, incomplete control and a large frontier. Require stability under reordering positions and menus. Test a fresh stdio process, wrong or expired revision, brief replacement, transport validation and isolation. Keep public replay of the chart counts free of private inputs and credentials.

This analysis addresses a maker's assumptions about measured consequences. It cannot establish which quantities should be rewarded, whether the player can predict them or whether the result is fun. The proposal study, browser counts and earlier transcripts remain unchanged.
