# What justifies this replay answer?

An AI game maker should be able to inspect the observations that would change a recommendation. This module exports a short proof of a **specific historical claim**, such as the fewest button presses a player had to change to win. A proof applies to one deterministic build, starting state and set of declared controls. The [standalone verifier](verify.py) uses the Python standard library. It reads only the supplied file and optional expected scope, and does not import the planner or a library of game outcomes.

[Try the examples](QUICKSTART.md) · [Study plan](plan.md) · [Browser challenge](switch.md) · [Recorded observations](../evidence/proof-switch.json) · [Per-question results](../evidence/proof-audit.json)

## An old fix can keep working after the advice expires

The exercise uses the recorded five-move Midnight Noodle Club puzzle. In Neighbors, the selected ingredient and its right neighbor feed the cats, then exchange places. In Spoon, Miso gets the selected card’s ingredient and Nori gets the spoon’s ingredient. The two ingredients then exchange places. The target orders differ too. Each digit below identifies one of the four buttons. Read a sequence from left to right.

| Sequence | Neighbors | Spoon |
|---|---|---|
| 33414 | Loss | Loss |
| 33124 | Win | Win |
| 33412 | Loss | Win |

Under Neighbors the first change must come by move three. All 16 endings starting with 334 fail. Independently, all 15 single-button alternatives to 33414 fail. The winning route `33124` changes two presses, on moves three and four. Those observations show both that the first change can wait until move three and that two edits are necessary. Under Spoon, `33414` still loses and `33124` still wins. But `33412` now wins too. A single change on the final move beats the old repair on both criteria.

The example was **selected after** comparing both rules in both directions. We then played all 26 relevant paths in each rule using ordinary keys on the pinned browser build. This produced 52 additional observations in network-disabled Chromium. The [driver](live.py) reads menus and headings. A [separate check](pivot.py) compared each observation to the earlier archive. These controls cannot estimate how often a real update would break a claim.

## Reconstruct or export

Run these commands at the package root. Use Python 3.13 for the research modules. For the independent check alone, Python 3.10 or later suffices.

```sh
C=research/decision_evidence/certificates
python -I -S "$C/verify.py" "$C/examples/neighbors-latest.json"
python -I -S "$C/verify.py" "$C/examples/spoon-fewest.json"
python -m research.decision_evidence.certificates.export --examples
python -m research.decision_evidence.certificates.study
python -m research.decision_evidence.certificates.stress
```

To repeat the physical browser test, prepare [the full checkout and pinned game](../timing/README.md) and run `python -m research.decision_evidence.certificates.live`. The public archive supports the recorded comparison without browser binaries or game files.

For an actual [series session](../memory/README.md), the caller may keep an explicitly local log of successful `manage_playtest_series` requests. Retain the chronological list from the first observation on a single revision. Store `tool`, `arguments` including the `request` field, and `result` holding the structured response from each call. End with a fresh read of the question of interest. Keep withdrawals and adverse results. Export only to a new private file.

```sh
python -m research.decision_evidence.certificates.export --ledger local.json --question 2 --out check.json
python -I -S research/decision_evidence/certificates/verify.py check.json
```

The reduced format supports `goal.op=eq` with Boolean target true and complete replay references only. It projects the observed flag and retains each recording identifier. Other terminal fields, free text, other questions, rankings and reference-game documents are left out. Treat action identifiers and even digests as potentially private. No upload, service call or public promotion occurs.

The exporter checks a complete supplied chain of observations and refuses a recorded withdrawal. Its result identifies the last write for that historical question. The offline verifier checks the mathematical relation over the retained records. A third party cannot infer the latest dispute status from an old file, authenticate hash provenance or reconstruct a missing button. Before acting, compare a fresh MCP read with the expected revision, scope and question, confirm the recordings and use an independently trusted digest. A copied, fabricated or truncated log can be self-consistent. Withholding a conclusion on dispute does not require erasing its history.

## The proof rule

Starting from an observed loss, fix a particular winning witness. On each recorded route require a menu before every input, distinct labels, a valid input, a definite terminal result and no contradictions. Every unseen route first leaves the observed tree through one missing edge. Optimistically allow any continuation after such an edge.

* **Latest first change.** A strictly later solution would have to match the original through the first changed position of the witness. Cover every ending below that prefix and rule out a win. If the original and witness differ only at the final button, the original ending already supplies the exclusion.
* **Fewest edits.** Count substitutions at the same position and unmatched trailing positions on either complete route. An unknown prefix that has used fewer substitutions than the witness might still match the entire original suffix. It needs a recording. A shorter known ending also pays for missed trailing positions. An unmatched extra command counts immediately.
* **Smallest sufficient subset.** For timing the closed-prefix endings and the witness are necessary. For edits, keep the original and witness. For each observed path, take the longest prefix with optimistic cost strictly below the goal. Keep the maximal such prefixes in the observed tree. Their subtrees are disjoint. Each must be covered by at least one actual recording to eliminate a potential better outcome. Choose one from each subtree not already covered by a mandatory route. This minimizes the number of whole records for the chosen witness under the stated proof rule. It assumes no knowledge of program semantics, state equivalence, future actions or a fixed remaining length. A stronger game model might require fewer.

The independent verifier rejects an optimistic untried edge or a superior observed win. It verifies sufficiency. A redundant valid observation need not cause rejection. Subset minimality is a separate property of the [exporter](reduce.py) tested against independent counts and exhaustive subsets.

## Audit of the primary order

Use every answer that the retained policy proved in the primary [history study](../memory/README.md). Build the proof using only observations available when that question stopped. The two objectives share losses. Each row below counts answers to one kind of question. The same losing run can appear in both rows. Available records count the distinct endings visible at that point. Adding those counts across questions repeatedly counts earlier plays. This is a review cost. Actual discovery costs remain in the history study.

| Claim | Answers proved | Available records, median | Required, median / p90 / max | Answers needing only two records | Total available records | Total required records |
|---|---:|---:|---:|---:|---:|---:|
| Latest | 1,497 | 132 | 5 / 17 / 65 | 466 | 251,786 | 14,309 |
| Fewest | 1,687 | 158 | 2 / 17 / 17 | 1,170 | 282,039 | 11,081 |

Deleting any one of the selected records left the claimed repair unverified across 25,390 single deletions. The [generated test](stress.py) also enumerated 160,816 subsets for 3,120 answers on 512 small trees, 423 with different terminal depths. The optimal sizes agreed and 9,003 additional single-record deletions failed as expected. [Stress receipts](../evidence/proof-stress.json)

### Repeat the selected actions under the paired condition

Freshly read the menus and terminal flags for the exact selected paths in the other recorded condition. This calculation uses archived observations for all four directions. It includes both paired Sky Post openings and both noodle rules. It never admits an old outcome as a new fact. Classify the incoming loss first. A changed original counts in the first column even if the old witness also changed.

| Task | Original now wins | Original loses, witness now loses | Pair stable but a better repair exists | Original claim re-proved | Stable pairs |
|---|---:|---:|---:|---:|---:|
| Latest | 241 | 1,103 | 45 | 108 | 153 |
| Fewest | 248 | 1,268 | 11 | 160 | 171 |

Even among stable pairs, replaying only the original and the old win would miss 45 changes in timing and 11 changes in minimum edits. Rechecking the selected records agreed with the full paired game on every claim. The scenarios were deliberately paired because they share legal input labels. Real revisions may add actions, alter goals or discard reset states. In that case start a new investigation and test all assumptions again. No population, causal or human-preference inference follows.
