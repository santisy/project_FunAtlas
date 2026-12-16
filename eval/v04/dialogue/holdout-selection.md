# Independent question selection

## Retired deckbuilder exercise

The retrieval implementer froze the [original scoring code and policy](retrieval-lock-1.json) before a separate assistant selected questions. The [question registration](holdout-lock.json) binds the input digests, quotas and dates. Both roles were AI assistants on the same project. No external benchmark or human relevance panel participated.

For each of English Steam reviews, Simplified Chinese Steam reviews and dated changes, select eight targets in that order. Use the first post-verification private preview. For public discussion posts use the second preview, which also contains the first completed forum batch, and choose six. Sort each pool by the SHA-256 of the UTF-8 bytes of the registration's order prefix followed directly by the observation key. Traverse in increasing order and skip games already selected across any source. Exclude the 36 initial development checks from both previews. Exclude the 72 confirmation checks before selecting forum posts. The first 24 targets happened to have zero overlap with those 72 checks.

The question author saw the selected English statements and game names. The author wrote 30 synthetic English questions, including 16 that supply a short project brief in a separate field. This tests whether retrieval can find a particular paraphrased source, including sources originally written in Chinese. Most questions contain the target game's name, sometimes only in the brief. They do not measure how often a real designer would ask the question, whether a different source answers equally well, or whether using the answer improves play. The scorer never sends the target key to the planner. Publish missed targets as well as hits.

The two private previews precede catalog completion. They served only to choose questions. This initial set was retired before scoring when the scope grew to six genres. Retain it under the original registration. Report which targets are no longer present, without replacing them or treating those withdrawals as retrieval failures.


## Six-genre exercise

The [new retrieval policy](retrieval-lock.json) was frozen before the question selector. The [selection script](../../../scripts/studio/field/questions.py) uses only released evidence, membership and audit exclusions. It never calls the planner or queries the index. The policy SHA-256 is `c4ca62f98b31b3ba727d001b7f514183e084bc2642bb60b0104dcaef1bfcc5ce`. Selector SHA-256 at 2026-12-15T15:29:48+00:00 is `c18b51852ffe14ef13b8ea9d52f07849a074a6f4938be6b9fd392420633cfd82`.

Take 12 different titles per group in the order specified by the selector. Within a group order all eligible notes by the SHA-256 of `funatlas-v04-fresh-questions-2/` followed by their UTF-8 evidence key. Take two article rules and two dated changes, then alternating English and Chinese reviews. In deckbuilders substitute two public discussion posts for the first two reviews. If a cell is exhausted take the first eligible note from any channel in the group. Exclude the first question set, evidence in all source audits and article rules from the eight development articles.

In each group write five questions with a short brief naming the title, five self-contained questions naming the game and two questions without a title or an explicit genre filter. The last two are difficult by design. A reference hit for an unnamed question measures the rank of only one possible precedent. Report the named and unnamed subsets separately. Freeze all questions and the edition digest before scoring. The author may see the designated English statements. The retrieval implementer does not see the cases while developing the system.

An amendment at 2026-12-15T15:34:57+00:00 added the independently planned post-admission audit to the exclusion list. Selector SHA-256 is now `f7820362a8e9f8e65b1f19bc4e25333236a09c7e550b6598571e5580dba3469b`. No question or target from this set had been chosen. Quotas, ordering and scoring are unchanged.

A second exclusion-only amendment at 2026-12-15T16:13:13Z added the two [precision samples](../../../docs/v04/precision-plan.md) and ten records inspected during a date-linkage pilot. The selector SHA-256 is now `47da3d25c46f22b305413c0db2fc08e877ec86b33d9bc16779b812b1e326b688`. Target selection has not started. Ranking, question quotas and scoring are unchanged.

An exclusion-only amendment at 2026-12-15T16:25:15Z also removes both sides of every assistant-reviewed player contrast and review-to-announcement comparison, including rejected pairs. These statements will be exposed during editorial review. No targets have been chosen. Selector SHA-256 is `e0685d2491dd369a92b1323c68ffbd7af4f1b857ac4f8e6418f9b68bd91ebed8`. Ordering, quotas and scoring are unchanged.

A planner validation amendment at 2026-12-15T16:38:36+00:00 preceded selection of the six-genre targets. The [six-genre registration before this amendment](retrieval-lock-2.json) has SHA-256 `c4ca62f98b31b3ba727d001b7f514183e084bc2642bb60b0104dcaef1bfcc5ce`. The [current registration](retrieval-lock.json) has SHA-256 `4594ee8626205af81094536c16be1f9264fa14d481c3efc205661bc64761fd48`. An unrelated feedback demo triggered the same validation failure twice. The validator now checks every proposed line index before the existing six-line retention step. The [protocol](protocol.md) records the failure and its reproduction. Prompts, retrieval, questions, selector, quotas, exclusions and scoring are unchanged.
