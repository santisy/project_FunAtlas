# Does the choice of passage hide player decisions?

A review can mention the rules in one paragraph and describe what the
player did elsewhere. We compared two non-overlapping passages from
each of 240 reviews. **Neither group reached the threshold for another extraction study.**
This diagnostic adds no notes to search.

## What did the readers find?

A **response** requires a reported action linked explicitly to a specific
gameplay constraint. An **action** alone need not explain the situation.
Both readers must agree to count a positive. The first four count columns
partition each sample. A split counts a disagreement on one side.

| Alternative passage | Measure | Both passages | Original only | Second only | Neither | Splits, original / second | Exact p |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Action and connective cues | Response | 0 | 0 | 3 | 117 | 0 / 0 | 0.25 |
| Action and connective cues | Action | 1 | 0 | 16 | 103 | 1 / 5 | 3.052e-05 |
| Other first-person alternatives | Response | 0 | 0 | 1 | 119 | 1 / 0 | 1 |
| Other first-person alternatives | Action | 0 | 4 | 2 | 114 | 0 / 1 | 0.6875 |

The [plan](../../../research/data_recovery/window-plan.md) required at least
ten responses in the second passage alone and more gains than losses within
a group. Passing that test permits a separate trial on fresh documents.
It never permits publication here. Each p value is a two-sided exact sign
test on gains and losses. Tests are descriptive. Repeated games, related
AI readers and multiple endpoints limit interpretation.

## Which reviews could we compare?

We started with 10,585 unused documents whose selected
passage had no first-person marker. A second window had to contain one.
We verified the original screening receipt and both source positions,
excluded previously selected passages and applied the safety rules.
The richer group required a possible action word and a connective within
the same alternative passage. Neither word guarantees an actual choice.

| Alternative | Eligible reviews | Sample | Games in sample | English | Simplified Chinese |
| --- | ---: | ---: | ---: | ---: | ---: |
| Action and connective cues | 293 | 120 | 113 | 96 | 24 |
| Other first-person alternatives | 1,084 | 120 | 119 | 103 | 17 |

Each [reader](../../../research/data_recovery/rubrics/window.md) saw only
one passage per review. Four isolated AI readers worked in two pairs.
They had no game metadata, earlier grades or model proposals. The original
and second windows can discuss different events. A positive on both sides
does not imply agreement about which event. These targeted samples cannot
estimate how often players behave this way.

[Sample and packet hashes](../../../research/data_recovery/audits/window-draw.json) ·
[Paired votes](../../../research/data_recovery/audits/window-votes.tsv) ·
[Results](../../../research/data_recovery/audits/window-audit.json)

Run `python -m research.data_recovery.window_audit` in the checkout to recompute
the table from public votes offline. The private replay also requires the
source archive, screen receipts, reader packets and original grade files.
