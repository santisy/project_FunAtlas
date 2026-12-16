# Running the review screen

FunAtlas uses two services in the offline dataset workflow. Gemini
Decision 2 routes a single review passage. DeepSeek Flash edits selected
passages into short attributed statements. A separate Decision request
can classify a proposed statement and a separate Flash request can reject
it. Each step has a different question and an independent receipt.
A review establishes what its author wrote, with the qualifications in
that passage. The procedure cannot establish every game's current rules
or infer why players enjoyed it.

**A normal install, consultation, MCP connection or offline test does
not start collection or call Decision.** None of the acquisition programs
requires an inbound connection. The operator needs private, permissioned
captures for replay. Never publish user credentials, raw responses,
review text, rating explanations or local logs.

## Connect Google Cloud

The [model](https://docs.cloud.google.com/gemini/platform/models/gemini/decision)
is `gemini-decision-2`, a Preview model with structured questions.
The [client](../../../scripts/studio/field/decision_cloud.py) uses the
global Decisions endpoint on `aiplatform.googleapis.com`, with the quota
project set explicitly. It gets short-lived tokens using
[Application Default Credentials](https://docs.cloud.google.com/sdk/gcloud/reference/auth/application-default/login).
It does not read refresh tokens into Python or store access tokens in
the repository. Review the [service requirements](https://docs.cloud.google.com/gemini/platform/models/capabilities/decisions/developer-guide)
before running against another project.

Use the same operator and home for every worker. On a remote terminal,
when user credentials are needed, sign in from a trusted browser. Never
share the resulting authorization code. An existing working setup should
skip login.

```sh
umask 077
gcloud auth application-default login --no-launch-browser
gcloud auth application-default set-quota-project "$GOOGLE_CLOUD_PROJECT"
.venv/bin/python -m scripts.studio.field.decision_cloud status \
  --project "$GOOGLE_CLOUD_PROJECT" --number "$PROJECT_NUMBER"
```

The status command checks the project binding and service state. Use
the separate `enable` action only for an intended service change on a
project you administer. Authentication or service status alone does not
prove that a prediction works.

## Enforce the cumulative Google spending limit

[The ledger](../../../scripts/studio/field/decision_ledger.py) lives at
`~/.local/share/funatlas/engine/decision-2.sqlite3`. It is shared by this
operator's workers, independent of repository checkout. It is separate
from DeepSeek accounting. For a **new** operator with no earlier charges,
create the ledger once with `--initialize`. It refuses to replace an
existing file. Do not delete, move, copy, truncate or roll it back to
recover headroom. An existing deployment should start by reading status.

```sh
.venv/bin/python -m scripts.studio.field.decision_ledger
.venv/bin/python -m scripts.studio.field.decision_screen --live-project "$GOOGLE_CLOUD_PROJECT"
.venv/bin/python -m scripts.studio.field.decision_screen
```

The middle command submits two synthetic probes the first time. Repeating
them reads the existing responses. The last command is a strict offline
replay. Costs use the [global Standard list price](https://cloud.google.com/model-garden/pricing)
of USD 0.10 per million input tokens including questions, checked on
16 December 2026. The largest permitted input has 262,144 tokens, so
each dispatch reserves USD 0.0262144 under the shared USD 100 limit.

* Before any network attempt a SQLite write transaction checks remaining
  allowance and records the full reservation. A failed reservation latches
  the stop across workers and restarts. No subsequent paid attempt is
  accepted. A validated response can release unused allowance from an
  earlier reservation.
* A confirmed response settles at reported token usage. Failed attempts
  retain the maximum amount, including rate limits and retries. The
  `reserved_usd` balance is **not a bill**. A transport failure without
  a known HTTP status, an invalid receipt or an interrupted job with a
  pending reservation blocks automatic resubmission of that input.
* The provider response, version, counts and accumulated units are checked
  at startup. The ledger keeps the first valid completion for each exact
  request hash. A repeated request for a different workflow reuses it.
* The request clock is shared. Longer inputs take more time slots. On
  HTTP 429, previously booked sends wait through a 70-second pause and
  resume at reduced speed for two minutes. This controls load separately
  from the charge reservation.
* This limit covers the local jobs using this ledger at the recorded
  tariff. It cannot cover another account, another copy of the ledger,
  unrelated applications, an upstream price change, tax or exchange rates.
  Recheck prices and reconcile billed usage before any tariff change.

## Run on an existing private archive

Review the [input populations](../../../research/data_recovery/plan.md)
and the [screen evaluation](decision-screen.md) first. Raw inputs,
sealed private draws and the public confirmation files must match.
The following commands operate from the repository root after the queues
have been built. Leave out `--live-project` to require offline receipts.

```sh
.venv/bin/python -m research.data_recovery.decision_pass fresh \
  --workers 8 --live-project "$GOOGLE_CLOUD_PROJECT"
.venv/bin/python -m research.data_recovery.inventory join
.venv/bin/python -m research.data_recovery.inventory status
.venv/bin/python -m research.data_recovery.expenses
```

The other original queues are `extension` and `recover`. The inventory
is created once with `inventory build`. The join verifies stored replies
and leaves missing results pending. The actual routing rule is versioned
in [routing.py](../../../research/data_recovery/routing.py). The first
diagnostic label in the raw response trace preserves the development
rule so that historical trials can still be replayed.

Use a separately supplied `DEEPSEEK_API_KEY` for the opt-in Flash stages.
The [Flash tariff](https://api-docs.deepseek.com/quick_start/pricing/)
distinguishes cache hits, misses and generated tokens. The
[expense verifier](../../../research/data_recovery/expenses.py) uses
receipt request times to distinguish peak and off-peak pricing with no
holiday overrides. It reconciles Flash responses against the independent
meter. Output from an individual experiment can include already cached
requests and an off-peak estimate. Do not add those amounts to the
verified total. Use `expenses --final` when all calls have settled. A
final report still displays holds and actual non-stop completions.
