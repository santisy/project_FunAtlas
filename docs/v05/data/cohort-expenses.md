# Provider costs for one review cohort

The [offline reconciler](../../../research/data_recovery/cohort_expenses.py)
prices the provider requests used by every row of a completed review panel.
This includes skipped drafts, rejections, transport holds and controls. It
excludes unrelated screening, the two masked readers, collection, storage,
operator time and serving. The figures describe usage at the project's
recorded tariffs. Only the providers can establish the final invoice.

## Run a reconciliation

Run from the repository root with authorized access to the original private
inventory, source queues, frozen results, scope checks and spending records.
The default command prints one aggregate JSON object. It opens databases
read-only and uses no credentials, provider clients or network requests.

```sh
.venv/bin/python -B -m research.data_recovery.cohort_expenses breadth-a
.venv/bin/python -B -m research.data_recovery.cohort_expenses breadth-b --after breadth-a
```

Select a complete [breadth panel](../../../research/data_recovery/breadth-plan.md)
from `breadth-a` through `breadth-d`, or a [release cohort](../../../research/data_recovery/release-plan.md)
from `reach`, `remainder`, `depth`, `tail` and `earlier`. The masked audit and
scope seals must exist. Repeat `--after` to include several earlier panels in
the comparison. Each named panel is replayed in full.

## Interpret the numbers

| Field | What it counts |
| --- | --- |
| `attributable` | Every distinct provider request used by this cohort, including its input screens. Each Google retry counts as a separate attempt. |
| `shared_with_prior` | The subset also verified in any panel named with `--after`. This is zero when no comparison is supplied. |
| `additional_after_screening` | Downstream requests absent from the comparison panels, assuming all input screens are already paid for. |
| `stages` | Separate figures for screening, drafting, first check, independent classification, rereading and scope assessment. |

To add panels without counting a request twice, subtract `shared_with_prior`
from each later panel's `attributable` figures after naming all earlier panels.
Keep USD and CNY separate. The comparison cannot establish when an operator
first paid for a cached request. A warm-up or a different experiment outside
the comparison could already have incurred some of the additional costs.

* Google Decision uses seven decimal places in USD. Each confirmed input token
  costs one ledger unit. Each failed or pending attempt retains the maximum
  262,144 units, including HTTP errors before a successful retry.
* DeepSeek Flash uses eight decimal places in CNY. The [same pricing code as
  the cumulative report](../../../research/data_recovery/expenses.py) checks
  each response against the meter and applies the peak or off-peak tariff at
  request start. It counts cached inputs and truncated responses. A failed
  request retains its original reservation.
* `confirmed_*` prices verified usage. `reserved_*` is the unresolved exposure.
  `upper_*` adds the two. Status counts distinguish failures, pending attempts
  and successful returns. A reconciled transport failure can carry a reserve
  even when `ready` is true.

## Verification and optional recording

The tool checks the panel's public block hashes, scope and audit bindings.
It reconstructs each request from the original input and replays the complete
decision path, including successful checks omitted from a later transport
hold. It checks the Google account balance in one query and reads the Flash
meter in short batches. Only matched requests enter the totals. Use the
[cumulative report](../../../research/data_recovery/expenses.py) to reconcile
the full provider history.

A missing request, changed stage, mismatched body, extra scope row or damaged
receipt stops reconciliation. Pending or invalid attempts prevent recording.
Failure returns a nonzero exit status. No diagnostic includes private text,
request keys or account details.

Add `--write` to seal a verified report in `research/data_recovery/costs/`.
The filename identifies the target and any comparison panels. The JSON binds
the source and audit files, scope, workflow, pricing code, selected receipts
and comparison results by SHA-256. An identical rerun is allowed. A different
file at the same destination blocks recording. This command performs no
publication or edition changes.
