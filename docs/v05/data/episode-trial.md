# A dedicated player action reader missed its first target

Our [earlier diagnostic](player-actions.md) found accounts of actions
that a general reviewer summarized as features. We [registered a
test](../../../research/data_recovery/episode-plan.md) of a separate
reader with explicit roles for the player's action and the associated
game event. We reserved all passages from that diagnostic.

The [new selection](../../../research/data_recovery/audits/episode-draw.json)
contains one passage per game. The first 384 titles were for development,
with 336 English and 48 Simplified Chinese passages. The original writer
returned 139 rules, 41 opinions, 29 wishes and 175 without a valid draft.
It labeled zero of these as personal actions. This is a targeted sample
with a first-person marker. A marker cannot establish a gameplay action.

| Development step | Count | What happened |
| --- | ---: | --- |
| Selected | 384 | Distinct games with a first-person cue |
| Proposed | 128 | The writer abstained on 256 |
| Passed structural checks | 96 | 12 shape, 11 source anchor, 5 safety or wording and 4 schema failures |
| Completed second check | 60 | 36 reached the generation limit |
| Approved by both model steps | 10 | 50 failed at least one content check |
| Fully endorsed by both blind readers | 7 | 3 failed the independent assessment |

The [receipt totals](../../../research/data_recovery/audits/episode-development-summary.json)
show 480 DeepSeek Flash calls, including all 36 unfinished responses.
The incremental estimated cost was CNY 2.75665768. The two independent
AI readers also saw two shuffled vetoes. They endorsed one. [Masked
votes](../../../research/data_recovery/audits/episode-development-votes.tsv)
and [agreement](../../../research/data_recovery/audits/episode-development-audit.json)
preserve both groups. The few endorsements cannot determine population
precision or recall.

**Development failed both minimums** of 16 approvals and 12 joint
endorsements. This method stops here. The 1,152 confirmation titles
remain unread by this experimental method. The study publishes zero
new records and changes no prior disposition.

From a checkout with dependencies installed, run the following offline
check against the public grades.

```sh
python -c 'from research.data_recovery.episode_audit import public; print(public("development")["passed"])'
```
