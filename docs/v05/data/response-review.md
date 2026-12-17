# What did a player do in response to a game situation?

**27 accounts across 27 games** passed all checks, from 171
[candidates](personal-actions.md) that two readers previously endorsed.
A statement about reaching a milestone can be entirely accurate without
explaining what the player chose to do. Two further AI readers checked
that distinction for every candidate.

The [bundled review edition](../../../eval/v05/editions/coverage-responses.json)
includes **15 of these accounts**. The other **12** are available
as a research supplement. The candidate rows below link to each batch.
Only batches in the edition manifest contribute to search or the engine study.

## A question a game maker might ask

*My puzzle has a difficult middle section. What should I watch for when a player gets stuck?*

These four examples were selected after review to illustrate different
responses. Each row points to one paraphrased [review note](../../../eval/v05/reviews/personal-coverage/observations.jsonl).
The two phrases occur in the same statement. To check its scope, pass
the key to [inspect_evidence](../snapshot.md#connect-a-maker-over-mcp)
with the installed edition ID from `dataset_status`.

| Game | Reported situation | Reported response | Evidence key |
| --- | --- | --- | --- |
| [The Elision Effect](https://store.steampowered.com/app/2621420/) | after getting stuck a couple of times | consulted a guide at one point | `g2621420-r5c3cf07b72c67e-1aa687443c` |
| [Spring Tales](https://store.steampowered.com/app/3194840/) | briefly got stuck on a puzzle | managed to solve it with a friend's help | `g3194840-r2c12f7b5b1e352-1b25765bf9` |
| [Netoo](https://store.steampowered.com/app/4017520/) | after getting stuck on level 25 | decided to be done for the day | `g4017520-rc535b672c7d2e3-44910a1e3b` |
| [Tandis](https://store.steampowered.com/app/1297210/) | could not solve most of its Dodecagon levels | gave up on a game | `g1297210-r72419011ec8911-2496731357` |

A maker could test an optional hint after a repeated unsuccessful attempt
and record requests for help, unaided completions and returns after a break.
A break for the day and abandoning a game have different meanings.
The accounts concern different games and different players. They cannot
establish that a hint prevents quitting or reveal the best time to show one.

## What did the two additional readers agree on?

| Sample | Cases | Gameplay response | Progress | Technical | Context | Unclear | Split | Response rate (95% interval) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| [coverage candidates](../../../eval/v05/reviews/personal-coverage/manifest.json) | 80 | 15 | 30 | 16 | 15 | 2 | 2 | 18.8% (11.7%–28.7%) |
| [coverage controls](../../../research/data_recovery/audits/response-coverage-votes.tsv) | 20 | 0 | 3 | 2 | 13 | 0 | 2 | 0.0% (0.0%–16.1%) |
| [depth candidates](../../../eval/v05/reviews/personal-depth/manifest.json) | 91 | 12 | 44 | 17 | 15 | 0 | 3 | 13.2% (7.7%–21.6%) |
| [depth controls](../../../research/data_recovery/audits/response-depth-votes.tsv) | 22 | 2 | 6 | 5 | 7 | 1 | 1 | 9.1% (2.5%–27.8%) |

The [decision procedure](../../../research/data_recovery/response-plan.md)
and [rubric](../../../research/data_recovery/rubrics/response.md) distinguish a
choice, change of strategy or explicit decision to stop under a gameplay
constraint from a completion milestone, software failure, play habit or
ambiguous account. A split means the two readers chose different categories.
Only agreement on **gameplay response** can qualify a candidate. All
42 controls stayed out, including the 2 that received
two response votes. Earlier doubts remain binding.

The coverage results are exploratory. We designed this check after
inspecting the first 80 candidate paraphrases. Additional ranges use the
same rubric without adjustments. Descriptive Wilson intervals refer to
the selected sample. The readers can make correlated errors. No count
estimates how common these responses are among players.

Run `python -m research.data_recovery.response_report coverage depth --check`
to verify the public votes, approved notes and this report offline. Original
passages and reader comments remain private. The audit added no provider
calls to the extraction ledger.
