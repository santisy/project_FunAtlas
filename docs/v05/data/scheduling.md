# How fast could Google Decision screen the queue?

Across all jobs, **10,609 valid answers in 900 seconds** gave
**11.788 answers per second**, a change of **-9.39%** from the
five-minute reference. Unsuccessful attempts added **USD 0.0524288**
in reservations. The fixed window failed the combined test.

The [plan](../../../research/data_recovery/pace-plan.md) fixed the interval
and both criteria before 12:13 UTC. Applying them before rounding required
at least 12,880 valid answers and at most nine unsuccessful attempts.

| Criterion | Observed | Result |
| --- | ---: | --- |
| At least 10% faster than the short reference | -9.39% | Fail |
| At most USD 0.25 in new failed reservations | USD 0.0524288 | Pass |

## What changed across the trials?

All times are UTC on 16 December 2026. Each interval includes its start and
excludes its end. The plan leaves one second between the short reference
and the cold pilot. Each row includes all cooperating workers.

| Interval | UTC | Seconds | Calls | Valid | Valid/s | HTTP 429 | Mean ms | p95 ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Earlier reference | 11:40:45–11:50:45 | 600 | 7,813 | 7,813 | 13.022 | 0 | 381.0 | 508 |
| Short reference | 11:50:45–11:55:45 | 300 | 3,903 | 3,903 | 13.010 | 0 | 377.0 | 496 |
| Cold pilot | 11:55:46–12:02:09 | 383 | 4,000 | 3,982 | 10.397 | 18 | 420.8 | 537 |
| Prewarmed pilot | 12:02:09–12:09:10 | 421 | 5,229 | 5,227 | 12.416 | 2 | 384.0 | 518 |
| Before fixed window | 12:03:00–12:13:00 | 600 | 8,076 | 8,074 | 13.457 | 2 | 382.2 | 514 |
| Fixed window | 12:13:00–12:28:00 | 900 | 10,611 | 10,609 | 11.788 | 2 | 394.7 | 527 |

* The short reference had 50 workers across seven jobs with a shared
  75 ms minimum delay and an input size adjustment. Relative to the ten
  minutes immediately before that reference, the fixed rate changed by
  **-9.48%**.
* The failed cold pilot at commit `dffb457` fetched credentials during
  dispatch. Across all jobs we saw 10.397 valid answers per second
  and 18 HTTP 429 responses. The
  [prewarmed pilot](../../../research/data_recovery/pace_trial.py) fetched
  credentials before scheduling each group. We saw
  12.416 valid answers per second and 2 HTTP 429 responses
  in that interval. Both exploratory windows retain interruptions, retries
  and recovery. Worker counts and minimum delays also varied. This
  comparison cannot identify what caused the initial burst.
* The fixed trial added 32 workers with a 26 ms minimum and a proportional
  byte delay on the same clock. The ten minutes directly before 12:13
  overlap the prewarmed pilot and include the new group's startup.
  Against that mixed interval the fixed rate changed by
  **-12.40%**. This sensitivity check does not enter
  the decision. Adding the rows would double count overlapping attempts.

Shared capacity, input lengths and the mix of jobs can change. This study
cannot measure a provider quota or isolate the effect of one setting.

## How were time and exposure counted?

We assign attempts by reservation time in the [shared ledger](../../../scripts/studio/field/decision_ledger.py).
Valid means a final `ok` status. It says nothing about classification
accuracy. The ledger lacks exact return times.
Wall time includes cooldowns, idle periods and restarts even if an extra
job stopped early. Mean and nearest-rank p95 use successful request
durations only. These exclude waiting for a send slot. An exact cache hit
adds no call. Each retry counts separately.

| Interval | Confirmed input tokens | Confirmed USD | Failed calls | Held USD | Upper USD |
| --- | ---: | ---: | ---: | ---: | ---: |
| Earlier reference | 1,466,633 | 0.1466633 | 0 | 0.0000000 | 0.1466633 |
| Short reference | 733,472 | 0.0733472 | 0 | 0.0000000 | 0.0733472 |
| Cold pilot | 748,812 | 0.0748812 | 18 | 0.4718592 | 0.5467404 |
| Prewarmed pilot | 979,242 | 0.0979242 | 2 | 0.0524288 | 0.1503530 |
| Before fixed window | 1,510,008 | 0.1510008 | 2 | 0.0524288 | 0.2034296 |
| Fixed window | 1,987,882 | 0.1987882 | 2 | 0.0524288 | 0.2512170 |

The recorded tariff is USD 0.10 per million input tokens before credits.
Every unsuccessful attempt retains the full 262,144 units (USD 0.0262144)
even if a later attempt succeeded. Held USD measures new reservations
in each interval. Upper USD adds those holds to confirmed usage.
Only the provider can determine the final bill.

## Reproduce the comparison

Run `python -m research.data_recovery.pace_report` to check the report
offline. The [public aggregate](../../../research/data_recovery/audits/pace.json)
splits the windows into disjoint intervals. Each contains status counts,
confirmed tokens, total units and pairs of successful duration in
milliseconds and frequency. The [report code](../../../research/data_recovery/pace_report.py)
pools those frequencies before computing each percentile.

The aggregate has SHA-256 `8159f5a1f4a47832fd07312bd999d78d937fba7348ee8fdc7b510b1c216c4006`. The operator can recheck
it with `--prepare` against the private ledger after the windows close
and all included attempts settle. This reads accounting and timing
metadata only. Use `--write` to rebuild this page from public data.
