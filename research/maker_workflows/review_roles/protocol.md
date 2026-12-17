# Who should see the examples when revising a game?

A design problem has local constraints. A relevant player account may help a reviewer spot a failure, yet it can also lead the maker to import an incompatible mechanic. We test whether a short, game-specific critique can carry the useful part without showing the raw examples to the final editor. This is a separate experiment on the same requests. The earlier 36-brief draft challenge and the resulting development decisions are not part of these scores.

## Why these roles

[CoBG](https://arxiv.org/abs/2606.01976), a June 2026 preprint, studies player reviews in a board game critique and revision loop. [IF-CRITIC](https://aclanthology.org/2026.acl-long.1147/) and [CriticGen](https://aclanthology.org/2026.aacl-long.178/) motivate task-specific constraints and actionable feedback. [Context compliance](https://aclanthology.org/2026.groundlm-1.21/) and [The Mechanics of Interference](https://aclanthology.org/2026.findings-acl.583/) study conflicts with retrieved information. This design changes information routing. It does not train a critic, modify hidden states, or borrow success rates from those papers.

## Assignment before opening main grades

Use all 150 design and all 150 revision requests from the sealed main trial, with their original constraints and comments. Start from exactly the same unassisted first proposal U on each request. Use A's existing static, query-focused evidence window on every source-enabled turn. Never choose a route based on a new grader, submission success, question text or topic. Include the unassisted drafts and all search failures. The original U is also a reference to measure the effect of extra work. Its comparison to revisions cannot identify a retrieval effect.

Use one independent reviewer and one independent final editor per distinct visible input. The reviewer sees the request, U and either no external examples or A's full selected set. Ask for one conditional failure specific to the draft, a protected constraint and an observable way to test the concern. Collect optional citations and limits separately. The editor sees the request, U, the conditional critique alone and either no external examples or that same A set. Both stages can disregard weak examples. The editor can keep the original. All alternatives have the same revision role, word limit, draft, original rules and number of independent stages. The external material increases input size. It is impossible to blind a role to the absence of sources. Use separate empty and populated packets. No actor sees another treatment of its own task. Controls in the populated groups receive the same rank-independent permutation at a given stage. Remove method names, judgments, history, provenance keys and ordinal ranks. A common critique is reused exactly across its two revision arms.

| Route | Reviewer sees examples | Editor sees examples |
|---|---|---|
| N | No | No |
| C | Yes | No |
| W | No | Yes |
| B | Yes | Yes |

Only the critic's question-specific concern and check pass into the editor. The critic's citation notes remain with the experiment. A proposal cannot assert that a hypothetical failure occurred or attribute it to a player. The full U text, whether kept or revised, is presented in exactly the same standalone field as each final option. Merge identical final texts before review, maintaining all arm memberships. Analyze all 300 paired tasks regardless of whether examples or proposed edits vary across conditions.

## Decision

Use the original independent design rubric and two fresh masked rankings of the five options, randomly permuted separately. For each pair both judges must prefer the same alternative to count a win or loss. Any disagreement or tie remains unresolved. Count rule compliance and ability to test a real choice independently. Two other fresh readers judge whether each submitted use of evidence is supported and relevant. They see the original question, stage text, cited material and stated link. They never receive an arm label or score. Check uncited content for factual overreach too. An error from either reader at either stage counts against that route. A factual contribution requires agreement on at least partial usefulness on at least one stage with a real cited account. A cited criticism can fail to affect an editor's decision. The study does not infer influence from the presence of a citation.

Prespecify C against N and C against W. A practical recommendation requires at least 30 net wins of 300 on both comparisons, a 95% author-block bootstrap interval strictly above zero, and two-sided exact paired sign p below .05 with Holm adjustment across the two comparisons. Also require at least 285 jointly feasible proposals for C and at least as many as the better of N and W minus six, with at most 15 flags in C and no more than six above W. Report other contrasts separately, each reader, effects per genre and revision status, use of sources and any harm from an extra edit. Report leave-one-author-out ranges. Automated preferences, checkability and feasibility do not test a shipped game's enjoyment or generalization to different maker models.
