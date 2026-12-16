# First review pass across titles

The four [supplements](../../../eval/v05/reviews) add **415 player
observations across 414 games** to the frozen comparison edition. Of those
games, **123** previously had no review note. These observations are English
paraphrases of individual reports and opinions, including requested
changes. They are model-checked. None can establish what most players want,
which rule is in the current build, or what caused an outcome.

The starting point has 13,848 player review notes. Replaying these four
supplements yields 14,263. The larger count of 15,922 in the offline
loader includes other note types. Including 717 store descriptions brings
the total to 16,639 searchable records. All 415 additions use the original
December 15 cutoff. Historical additions never advance a live collection
cursor. This comparison does not change the default edition.

## Qualification

We fixed [all four panels](../../../research/data_recovery/breadth-plan.md)
before the two readers saw them. The first 5,632 priority passages came
from a rotating pass over 5,362 games. The separate 1,334 controls make up
the rest of panel A. The [aggregate](../../../research/data_recovery/audits/breadth.json)
includes all four panels even when a panel would miss a target on its own.

| Panel | Inputs | Valid drafts | Independent classifications | First passes | After scope | Core endorsed | All endorsed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A including controls | 2,358 | 670 | 409 | 88 | 53 | 50 | 48 |
| B | 1,536 | 1,024 | 673 | 170 | 136 | 127 | 121 |
| C | 1,536 | 1,065 | 747 | 203 | 150 | 143 | 141 |
| D | 1,536 | 1,011 | 698 | 172 | 121 | 108 | 105 |
| Total | 6,966 | 3,770 | 2,527 | 633 | 460 | 428 | 415 |

A first pass requires the initial model review, independent classification
and second model reading. A separate Flash request then tests every
sentence against its passage for speaker, event, material limits, meaning
and specificity. It sees no topic proposals or previous verdicts. Two
isolated AI readers also rate **every** first pass and 24 held proposals
per panel. Neither sees the scope check or the other's vote. Core requires
both to endorse source support and value to a game designer. All also
requires both to endorse every supplied field.

### What did the extra reading change?

Only priority records determine qualification. One [control](low-score.md)
passed both checks and is included above.

| Priority records | Before scope | After scope | Held by scope |
| --- | ---: | ---: | ---: |
| Records | 632 | 459 | 173 |
| Both endorse support and usefulness | 561 (88.8%) | 427 (93.0%) | 134 |
| Both also endorse all fields | 540 (85.4%) | 414 (90.2%) | 126 |

The fixed requirements were at least 80 readings, 90% joint core and
85% joint full endorsement after the additional check. Descriptive 95%
Wilson intervals after this check are 90.3–95.0% for core and 87.1–92.6%
for full endorsement. The estimates describe this title-weighted cohort.
Repeated games and related readers limit independence. Panel D alone had
108/121 core endorsements (89.3%). Later material needs its
[own audit](../../../research/data_recovery/release-plan.md).

The additional review withheld 61 records over the event, 47 over limits,
28 over meaning, seven over specificity and two over the speaker. Another
28 responses stopped before completion. **126 of the 173 held records had
two full endorsements.** The check improved precision at a real loss of
coverage. The excluded cases remain private research leads. A further 45
of the 459 eligible priority records had a negative or split reader vote.
None of those entered the edition.

## Usage attributed to the four panels

The [reconciliation](cohort-expenses.md) counts all input screens, skips,
rejections, proposals and follow-up checks in these panels. It found no
shared request keys across panels.

| Panel | Flash, CNY | Decision, USD | Decision retry reservations, USD |
| --- | ---: | ---: | ---: |
| [A](../../../research/data_recovery/costs/breadth-a.json) | 6.3704 | 0.08084 | 0.15729 |
| [B](../../../research/data_recovery/costs/breadth-b-after-breadth-a.json) | 9.6797 | 0.09154 | 0.05243 |
| [C](../../../research/data_recovery/costs/breadth-c-after-breadth-a-after-breadth-b.json) | 10.7567 | 0.09855 | 0.15729 |
| [D](../../../research/data_recovery/costs/breadth-d-after-breadth-a-after-breadth-b-after-breadth-c.json) | 10.3146 | 0.09547 | 0.10486 |
| Total from unrounded ledgers | 37.1215 | 0.36640 | 0.47186 |

At an illustrative CNY 7 per USD, confirmed usage estimates amount to
CNY 0.0956 per admitted observation. The Flash requests ran at peak
prices. The retry column represents conservative reservations for 18
rate-limited attempts. These are separate from confirmed usage. The
calculation excludes the independent AI readers, other experiments,
collection, storage, and serving. It cannot reconcile a provider invoice.

## Reproduce without credentials

Run from the repository root after installing the development dependencies.

```sh
python -m research.data_recovery.breadth_report
python -m research.data_recovery.public_edition
python -m pytest -q tests/studio/test_supplemental_edition.py
```

The public replay recomputes votes and qualification, checks every delta
against its parent, matches admitted keys to signed-off masks and six
request digests, and validates attribution. It cannot assess the semantic
match without the private original. An authorized operator with the
archives, ledgers and reader files can also replay each panel with
`python -m research.data_recovery.stage_breadth a`, substituting b, c or d.
This repeats the source and byte-range checks without paid calls.
