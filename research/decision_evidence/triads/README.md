# Can an announcement explain a player's account?

**No three-source case qualified.** We looked for a rule, a player’s experience and a developer update describing the same action. Of the [140 rule–player pairs](../links/README.md), 71 concerned games with at least one eligible update. Those 71 pairs span 23 games. These links involve 64 operation descriptions, 33 rule statements and 68 player statements. The 86 released update statements represent 58 documents. The other 39 games in the casebook have no eligible update. Publication dates do not establish which version anyone played.

## The near miss

One player on 5 February 2017 described enjoying the kill, reward and upgrade loop in Clicker Heroes. On 22 June 2026 the [developer announced controller support](https://store.steampowered.com/news/app/363970/view/1835871199314072) for game actions including earning gold and improving heroes. A [30 November 2026 wiki revision](https://en.wikipedia.org/w/index.php?oldid=1388772599) ties monster kills to gold and upgrades. The 2017 account predates the controller announcement by more than nine years. It supplies no evidence that the new controls changed that player's experience. The wiki summary adapts English Wikipedia contributors' text under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).

An initial screen rejected the update passage. The [format check](format.md) let the core pass after recognizing bare paragraph tags. One adjacent region still failed. The complete source context required by this check remains unavailable. No source approval and no claim of a three-way connection were added.

## Full accounting

| Frame | Comparisons | Same action | Nearby | Separate |
|---|---:|---:|---:|---:|
| Rule and update | 150 | 4 | 17 | 129 |
| Player account and update | 312 | 1 | 29 | 282 |
| Existing link and update | 331 | 1 | 24 | 306 |

One update could be compared with several pairs. The 331 combinations in the last row are the candidate triples. Of these, 36 shared at least one normalized content term. Only the *Clicker Heroes* example matched on the action in all three readings. It failed the subsequent source check. The [plan](plan.md) requires all combinations, independent orderings and separate grades for shared words, neighboring operations and the specific action. Codex performed all three readings, and may have recognized previous examples. These are related observations. They cannot estimate the true number of relevant patches or how many were missed in the entire library.

For example, the [reasons](reasons.tsv) preserve the other adjacent cases, including those with a related mechanic but a different decision. Keep the individual records available even when the combined interpretation fails. A negative result led to the [formatting audit](../formatting/README.md), which checks how much recoverable context the parser alone may hide.

Run the [public replay](../replay.py) to reconstruct the complete [331 dispositions](../evidence/triads.json) from the three marked sheets, [candidate update set](../evidence/triad-changes.json), [source check](../evidence/triad-source.json) and casebook. This follow-up is separate from a [prior proposal](../../maker_workflows/change_pairs/method.md) to review a broader set of update and report pairs.
