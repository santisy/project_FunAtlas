# What do the interaction highlights show?

The installed edition contains **560 highlighted notes**. Of these, 15 across 15 games come from a [separate reading of first-person passages](personal-actions.md). Those writers describe an action they took. The rest of this page measures how often we could identify two related phrases in notes already published. The two procedures have different denominators.

**545 of 1,443 review notes have paired highlights. They cover
478 of 1,065 games in the study.** Of these links, 491 describe a
reported game effect, 54 capture a feeling or evaluation and **0 describe
what the player actually did in response**. A rule can permit a move without
the writer ever making it. See the [study of player actions in summaries](player-actions.md).

Each link marks a cue and a response in one existing note. Read the full
statement and its limits alongside the highlights. The evidence grade
and search eligibility stay unchanged. A link adds no new source, player
or observation.

| Stage | Linked notes | Approvals withheld | Game effect | Player action | Feeling | Games with links |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [remainder](../../../eval/v05/interactions/remainder.jsonl) | 545/1,443 (37.8%) | 107/652 (16.4%) | 491 | 0 | 54 | 478/1,065 (44.9%) |

## Which proposals reached the audit?

Under the [registered plan](../../../research/data_recovery/interaction-index-plan.md),
DeepSeek Flash proposed at most one pair per note. A second call checked
the pair against the original passage. Any negative or uncertain answer
vetoed the pair. Invalid pairs include incomplete output and errors in
format or phrase boundaries. Holds cover unresolved requests. Pass and
veto rates use all notes in the stage.

| Stage | Notes | Skipped | Invalid pair | Invalid check | Holds | Passed | Vetoed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [remainder](../../../research/data_recovery/audits/links-remainder-proposals.tsv) | 1,443 | 539 | 24 | 44 | 0 | 652/1,443 (45.2%) | 184/1,443 (12.8%) |

The audit covered **815 proposals**. It included every approval and used
a hash to select up to one veto per four approvals as controls. Two AI
readers independently graded each packet of up to 240 proposals without
seeing the verdicts.

Core requires both readers to endorse source support and design relevance.
Full also requires accurate phrases and type. Split means exactly one reader
gave full endorsement. The last four columns use graded proposals only.
A dash means no denominator.

| Stage | Verdict | Graded | Core | Full | Split | Neither full |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| [remainder](../../../research/data_recovery/audits/links-remainder-votes.tsv) | [Approved](../../../research/data_recovery/audits/links-remainder-audit.json) | 652/652 (100.0%) | 576/652 (88.3%) | 545/652 (83.6%) | 39/652 (6.0%) | 68/652 (10.4%) |
| [remainder](../../../research/data_recovery/audits/links-remainder-votes.tsv) | [Veto control](../../../research/data_recovery/audits/links-remainder-audit.json) | 163/184 (88.6%) | 79/163 (48.5%) | 53/163 (32.5%) | 9/163 (5.5%) | 101/163 (62.0%) |

The [earlier study](interactions.md) required 90% core and 85% full endorsement
on approvals for confirmation. Both rates fell below those marks in `remainder`.
Here each approved link needed both readers' full endorsement. The audit
withheld 107 approvals. All vetoes stayed out, including the
53 controls both readers fully endorsed.

Readers can share errors. The controls cannot measure missed links among
skipped notes. The study cannot establish how common a response is, what
caused it or whether the highlights help designers.

## What did the readings cost?

Development and confirmation qualified the method and contributed zero
links. Each release stage shows only its additional cost. The total counts
each run once, including unfinished replies and unresolved calls. Estimated
Flash charges plus reserves total **21.20376976 CNY**. The estimates exclude
collection, writing the original notes and the separate AI audits.

| Run | First calls | Checks | All calls | Unfinished | Holds | Estimated CNY | Reserved CNY |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [development](../../../research/data_recovery/audits/interactions-development.json) | 256 | 190 | 446 | 15 | 0 | 2.56134984 | 0.00000000 |
| [confirmation](../../../research/data_recovery/audits/interactions-confirmation.json) | 803 | 522 | 1,325 | 31 | 1 | 7.04317400 | 0.03914800 |
| [remainder](../../../research/data_recovery/audits/links-remainder-run.json) | 1,443 | 880 | 2,323 | 44 | 0 | 11.56009792 | 0.00000000 |
| Full study | 2,502 | 1,592 | 4,094 | 90 | 1 | 21.16462176 | 0.03914800 |

## Reproduce this release

The pinned [review edition](../../../eval/v05/editions/coverage-responses.json)
and `recheck` news edition share the
[packaged snapshot](../../../src/funatlas/data/v05/manifest.json).
Run `python -m research.data_recovery.link_report --check` from the checkout
to replay masked votes, check the public receipt summaries and rebuild
the [pinned index](../../../src/funatlas/data/v05_links/links.json) offline.
Use `--write` to regenerate this page. Public files omit the raw passages,
reader explanations and individual billing records.

Index SHA-256 `597155345c28b3226d0e4402fee80b467f3b4121c6a1a85adb4137e7298d05b8`.
