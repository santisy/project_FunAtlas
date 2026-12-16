# Decision scheduling experiment

The early production workers share a conservative clock. While more than
half of the two input queues remained, we measured whether a second set of
workers could finish useful work sooner. Every additional request uses a
passage in the existing inventory. Every worker shares the same durable
account, atomic maximum reservation, sticky USD 100 stop, model, question,
length checks, response cache and cooldown. No new corpus or higher service
tier. An exact cache hit contributes no new call. A transport uncertainty
never authorizes another request.

## Development observations

Use the reservation timestamp of each attempt and UTC windows with an
exclusive end on 16 December 2026. The decision ledger stores reservation
time and network duration separately. It does not store exact return time.
Use the final status for each reservation. Report the number of accepted
results per wall second and the observed HTTP 429 count. Failed requests
keep their full reservation. Do not remove cooldowns, restart costs or
failed configurations. Include calls across all cooperating workers.

* At 11:50:45–11:55:45 the seven primary jobs had 50 workers with a common
  75 ms floor plus a byte-dependent delay. Use this as the short reference.
* From 11:55:46 to 12:02:09, stagger three additional slices at 24 workers
  and 42 ms, 28 and 29 ms, then 36 and 21 ms. This period includes an
  initial burst of rejections. [The initial code](../../scripts/studio/field/decision_cloud.py)
  fetched credentials inside the dispatch path. That could let several
  threads send together. The observed burst alone cannot identify a cause.
  The original trial program is in commit `dffb457`.
* From 12:02:09 to 12:09:10, acquire credentials before scheduling groups.
  The three successive slices used 36 workers and 21 ms, 24 and 35 ms,
  then 36 and 20 ms. Their windows can overlap. A rate limit in any job
  ends the additional work after the current group. Include the full
  recovery interval. These are exploratory windows selected after looking
  at the results.

These intervals refer to each job's contribution to a single shared
schedule. Other processes retain their existing settings. The second,
third, fifth and sixth slices ended before their planned length. The
original jobs still cover those positions. Audit their final status
against the original inventory.

## Fixed comparison

A seventh production slice started at 12:09 UTC with 32 additional
workers, a 26 ms contribution, the proportional byte delay and a credential
refresh before a group. It covers extension offsets [112000, 146203),
including any already successful survey calls. The original workers keep
their common clock. Choose **12:13:00–12:28:00 UTC** before this interval
starts. Keep exactly 900 wall seconds even if the new process stops,
encounters a rate limit or falls back to the original workers alone. Do
not start another live Decision job during the fixed window. No gap in
review collection, extraction or independent quality checks is necessary.

Count the final valid answers per elapsed second across all jobs as the
primary outcome. Compare with the original reference and also its
immediately preceding ten minutes. Report tokens, calls, HTTP 429s, mean
and p95 request duration for successes, and incremental reserved exposure.
A useful operating point should improve the valid rate by at least 10%
over the short reference without consuming more than USD 0.25 in new
failed reservations during the fixed window. A successful run warrants
monitoring longer intervals, since shared cloud capacity can change.
These measurements describe this setup. They cannot establish a provider
quota or isolate the causal effect of one scheduling parameter.

The [model documentation](https://docs.cloud.google.com/gemini/platform/models/gemini/decision)
describes shared Standard PayGo. Google's [429 guidance](https://docs.cloud.google.com/gemini/platform/models/deploy/error-code-429)
motivates smooth traffic and incremental load changes. No quota change
or new billing commitment is part of this experiment.
