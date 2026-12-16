# What happens after a game action?

**Confirmation passed. This permits a separate study on later data.** This experiment adds zero records to search. The question
is whether we can expose an existing relationship without implying a
cause or changing the player's account.

For example, consider an illustrative note about a failed delivery.
Losing a ticket describes a game effect. Taking a shorter route on the
next attempt describes an action. Feeling reluctant to retry describes
an experience. Evidence of the first alone cannot establish the others.

## Two readings

The [registered cohort](../../../research/data_recovery/interactions-plan.md)
contains 1,059 review notes from the [reach edition](../../../eval/v05/editions/reach.json).
All lack an explicit condition and response field. DeepSeek Flash copied
two nonoverlapping spans from a note or abstained. Another Flash call
read the original passage alongside the note. A missing or uncertain
answer to any required check withheld the proposed link.

| Cohort | Notes | Second readings | Approved | System effect | Player action | Feeling | Calls | CNY estimated | CNY reserved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [Development](../../../research/data_recovery/audits/interactions-development.json) | 256 | 190 | 141 | 131 | 0 | 10 | 446 | 2.56134984 | 0.00000000 |
| [Confirmation](../../../research/data_recovery/audits/interactions-confirmation.json) | 803 | 522 | 385 | 366 | 1 | 18 | 1325 | 7.04317400 | 0.03914800 |

The three types count model approvals before audit. A permission,
obligation or suggestion does not document what a player actually did.
Counts describe the selected notes and the extraction method. They do
not measure how often any response occurs.

## Independent assessment

Two isolated AI readers assessed a shuffled sample without the model
verdict. Core endorsement requires both to judge the link supported and
useful to a designer. Full endorsement also requires accurate boundaries
and type. Agreement includes cases where neither reader fully endorsed
the proposal. Intervals are descriptive 95% Wilson intervals on joint
full endorsement. The strata were sampled separately.

| Cohort | Verdict | Population | Core | Full | Interval | Agreement |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| [Development](../../../research/data_recovery/audits/interactions-development-votes.tsv) | [Approved](../../../research/data_recovery/audits/interactions-development-audit.json) | 141 | 134/141 (95.0%) | 130/141 (92.2%) | 86.6%–95.6% | 137/141 |
| [Development](../../../research/data_recovery/audits/interactions-development-votes.tsv) | [Vetoed](../../../research/data_recovery/audits/interactions-development-audit.json) | 34 | 18/34 (52.9%) | 11/34 (32.4%) | 19.1%–49.2% | 28/34 |
| [Confirmation](../../../research/data_recovery/audits/interactions-confirmation-votes.tsv) | [Approved](../../../research/data_recovery/audits/interactions-confirmation-audit.json) | 385 | 154/160 (96.2%) | 146/160 (91.2%) | 85.8%–94.7% | 158/160 |
| [Confirmation](../../../research/data_recovery/audits/interactions-confirmation-votes.tsv) | [Vetoed](../../../research/data_recovery/audits/interactions-confirmation-audit.json) | 105 | 26/60 (43.3%) | 19/60 (31.7%) | 21.3%–44.2% | 57/60 |

Only approved confirmation proposals count toward the thresholds of
120 or more audited, 90% core and 85% full. Vetoed proposals measure
opportunities the second reading may have missed. Both readers can
make the same mistake. This study measures agreement with the source
and does not establish user preference or causal effects.

Recompute the masked results and check the receipts from the checkout
with `python -m research.data_recovery.interaction_report`. Operators
with authorized captures can replay `research.data_recovery.interaction_audit`
for each cohort.
