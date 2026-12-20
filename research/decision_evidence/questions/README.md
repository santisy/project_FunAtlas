# One more question

The developer supplies Decision Lab with a complete tree of moves and outcomes for one build and starting condition. The lab then checks whether a **fact the player can see** would change the recommended move. A screenshot may leave out the last card the player used.

**Try it.** Open the offline reader, choose **Try a follow-up question** and switch between Sprint and Tailwind. Then choose **Load an unresolved pair**. For a client, run the [local MCP profile](../lab/README.md) with `--clarify`. [The recorded exchange](../evidence/mcp-questions.json) replaces the 733 submitted positions with their exact digest and count. [The test](acceptance.py) rebuilds them.

## A case that changes the reply

In *Sky Post* revision 1, weather seed 733, six histories reach the same menu with 16 km traveled, four fuel and one flight left. The goal is at least 22 km. A player might ask the following question.

> “Can I still deliver the parcel? I have one flight left.”

The first two rows each summarize three histories. The last row shows the answer when the previous card is unknown. Distances include the final flight.

| Last card played | Choose Glide | Choose Sprint | Choose Tailwind | Defensible answer |
|---|---:|---:|---:|---|
| Sprint | 19 km | 21 km | 20 km | No way to deliver |
| Tailwind | 22 km | 21 km | 20 km | Glide reaches the target |
| Unknown | 19 or 22 km | 21 km | 20 km | Ask for the last card |

The one-based button prefixes `11122` and `12133` give the first two witnesses. Their histories differ earlier, too. This observation cannot establish why Glide changed. In revision 2, weather 1991, even the previous action, Storm Run, is the same at `13233` and `21223`. Sprint reaches 23 km from one, with 21 km the best possible from the other. Refuse to advise on that partial state.

Another example involves two *live* choices. In original 1, weather 733, Balloon, Fuel Stop and Sun Sail are available after both `1111` and `2213`. A distance of 11 km in the former identifies a group with a shared winning option. At 10 km in the latter only Fuel Stop preserves a win for that position. The fuel counts differ too. A field can distinguish histories without explaining the mechanism.

## Measurement

The [plan](plan.md) fixes the first three fields, cost and transfer definitions. [History](followup.md) is a separate exploratory protocol written after the 119 ambiguous positions were known. Input hashes are in [plan.json](plan.json). The first run covers every declared input across four final charts and two weather settings each. The original 733 charts match the two browser recordings on all 1,466 prefixes including terminals. Six other tables come from archived charts only. Each table has 247 positions where the player must act and 486 endings. The first five result columns count positions we could resolve, out of 247 per table. The two cost columns count individual follow-up questions. These positions share earlier moves, and the counts give no estimate of how often a player reaches them.

| Table | Menu alone | + distance | + fuel as well | All three counters | Also last action | Best fixed cost | Adaptive cost¹ |
|---|---:|---:|---:|---:|---:|---:|---:|
| Original 1 · 733 | 31 | 150 | 247 | 247 | 247 | 313 | 313 |
| Original 1 · 1991 | 31 | 143 | 247 | 247 | 247 | 320 | 317 |
| Original 2 · 733 | 13 | 113 | 217 | 247 | 247 | 398 | 387 |
| Original 2 · 1991 | 13 | 66 | 218 | 247 | 247 | 444 | 431 |
| Revision 1 · 733 | 13 | 91 | 213 | 223 | 247 | 424 | 391 |
| Revision 1 · 1991 | 13 | 88 | 208 | 226 | 247 | 432 | 397 |
| Revision 2 · 733 | 13 | 74 | 204 | 208 | 247 | 450 | 407 |
| Revision 2 · 1991 | 13 | 69 | 196 | 212 | 245 | 463 | 424 |
| **Total** | **140** | **794** | **1,750** | **1,857** | **1,974** | **3,244** | **3,067** |

¹ Both cost columns use three fields, with early stopping. The best of six fixed orders was selected per table after measurement. Distance, fuel, then flights left was cheapest in each. Asking adaptively saved 177 questions (5.46%) at equal coverage. Always asking three costs 5,928. Fuel alone settles 459 histories, flights left alone 266, distance and flights left 1,089, fuel and flights left 766.

With the three counters 1,355 histories share a preserving action with all other matching histories and 502 can no longer succeed. Only 1,767 support naming the entire winning set. All remaining 119 mix success and failure within a visible group. With the previous action available the adaptive method costs 3,110 total questions, versus 3,363 for the declared simple four-field order. It asks zero, one, two and three times at 140, 660, 1,078 and 98 positions. The first field remains distance at 1,692 and fuel at 144.

**Small table effect.** With three counters, 644 histories form groups of one. Adding one, two and three previous moves raises this to 1,012, 1,429 and 1,553. Two prior moves settle all 1,976 in these exact charts. That finding is consistent with looking up particular histories. It supplies no basis for deployable rules.

## Failure on transfer

Each result cell gives **wrong answers / answers attempted**. The **Positions** column counts all the cases tested. Unanswered cases stay in the population. For a live answer this diagnostic tries the alphabetically first common action. Another action could still work on the new version. A false statement of closure is also an error. These rules were fixed for the first phase.

| New input | Positions | Menu | Three fields | Adaptive three | Four fields | Adaptive four |
|---|---:|---:|---:|---:|---:|---:|
| Remove queried prefix, within same table | 1,976 | — | 36 / 1,241 | 102 / 1,647 | 2 / 964 | 89 / 1,742 |
| Change weather from 733 to 1991 | 988 | 17 / 106 | 48 / 660 | 82 / 840 | 44 / 591 | 88 / 901 |
| Swap revisions in both directions | 988 | 0 / 52 | 46 / 409 | 126 / 685 | 15 / 366 | 126 / 804 |

Removing one's own row keeps other overlapping histories available. It probes reliance on that row only. In the weather pairs, indexed by original 1, original 2, revision 1 and revision 2 respectively, 139, 111, 247 and 247 action histories are shared. Of those, 48, 91, 148 and 148 match on the menu and three fields. Only 48, 79, 134 and 137 also match on the winning move set. Between revisions each direction and weather shares 247 histories, 28 matching situations and 27 matching sets among the 28.

In original 2 after `112`, the same named history and all four fields admit Bolt in weather 733. In 1991 only Fuel Stop keeps delivery possible. In the two revisions at 15 km, three fuel and one remaining flight, Storm Run reaches 22 at `23221` in revision 1. The matching three-field state `12223` in revision 2 can travel at most 20. Always submit a fresh tree for changed conditions.

## Scope and verification

The solver intersects the sets of moves that allow **at least one** winning continuation. Its claim concerns existence, never a guarantee about subsequent play. A uniform group of closed states is separately answerable. Otherwise a finite search maximizes the number of resolvable prefixes, minimizes summed question cost, then depth, then field name. The solver may ask about a previous action. It may never ask for the right next action, a history identifier or a future outcome. For arbitrary maker inputs the caller must enforce this separation, the completeness of the menu, stable card names and the initial condition.

The bit-mask oracle enumerates terminal histories independently. The interface verifies 10,129 steps across the two strategies with 1,716 distinct requests. A separate 512-tree differential run checks 7,109 steps with zero through six candidate fields. All 512 damaged copies stop with a gap. The two isolated clients run 18 calls with five deliberate rejections. Browser checks reconstruct the 3,110 four-field questions and every stop from the controls.

Run from the bundle or repository root in the locked environment.

```sh
python -m research.decision_evidence.replay
python -m research.decision_evidence.questions.verify
python -m research.decision_evidence.questions.stress
python -m research.decision_evidence.questions.acceptance
```

See the [first comparison](../evidence/questions.json), [history and deletion checks](../evidence/history.json), [trace digests](../evidence/question-traces.json) and [stress receipt](../evidence/question-stress.json). The profile holds no persistent player identity. It cannot determine a correct hidden rule, measure enjoyment or automatically recognize that a caller has mislabeled a different build.
