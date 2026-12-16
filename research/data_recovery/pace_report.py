"""Check the Decision scheduling study offline, or seal a read-only ledger aggregate."""

import argparse
import sqlite3
import time
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from itertools import pairwise
from pathlib import Path

from scripts.studio.field import decision_ledger as ledger

from .expenses import Inconsistent, failure, require, snapshot
from .receipts import canonical, digest

PLAN = Path(__file__).with_name("pace-plan.md")
PLAN_SHA256 = "c06496c80bebfc9658c5d2332fc1a233218db65b756af88b9ac89f44b98cca11"
EVIDENCE = PLAN.parent / "audits" / "pace.json"
REPORT = Path("docs/v05/data/scheduling.md")
TARIFF = "decision-2-global-standard-2026-12-16"
DAY = "2026-12-16"
NS = 1_000_000_000


def utc(clock):
    return int(datetime.fromisoformat(f"{DAY}T{clock}Z").timestamp())


WINDOWS = {
    "Earlier reference": ("11:40:45", "11:50:45"),
    "Short reference": ("11:50:45", "11:55:45"),
    "Cold pilot": ("11:55:46", "12:02:09"),
    "Prewarmed pilot": ("12:02:09", "12:09:10"),
    "Before fixed window": ("12:03:00", "12:13:00"),
    "Fixed window": ("12:13:00", "12:28:00"),
}
# Split overlapping comparisons at their boundaries. Each attempt enters one period only.
EDGES = sorted({point for window in WINDOWS.values() for point in window})
PERIODS = [
    (start, end)
    for start, end in pairwise(EDGES)
    if any(a <= start and end <= b for a, b in WINDOWS.values())
]


def final_status(status):
    return isinstance(status, str) and (status in {"ok", "invalid"} or failure(status))


@dataclass
class Counts:
    status: Counter = field(default_factory=Counter)
    ok_ms: Counter = field(default_factory=Counter)
    input_tokens: int = 0
    units: int = 0

    @property
    def ok(self):
        return self.status["ok"]

    @property
    def held(self):
        return self.units - self.input_tokens

    def public(self, start, end):
        require(
            all(final_status(s) and type(n) is int and n > 0 for s, n in self.status.items())
            and all(
                type(ms) is int and ms >= 0 and type(n) is int and n > 0
                for ms, n in self.ok_ms.items()
            )
            and self.ok_ms.total() == self.ok
            and type(self.input_tokens) is int
            and self.ok <= self.input_tokens <= self.ok * ledger.MAX_INPUT
            and type(self.units) is int
            and self.held == (self.status.total() - self.ok) * ledger.MAX_INPUT,
            "Invalid Decision period totals",
        )
        return dict(
            start_utc=start,
            end_utc=end,
            status=dict(self.status),
            confirmed_input_tokens=self.input_tokens,
            units=self.units,
            ok_ms=sorted(self.ok_ms.items()),
        )

    def latency(self):
        if not self.ok:
            return "—", "—"
        total = sum(ms * n for ms, n in self.ok_ms.items())
        cumulative = 0
        for ms, n in sorted(self.ok_ms.items()):
            cumulative += n
            if 100 * cumulative >= 95 * self.ok:
                return f"{total / self.ok:,.1f}", f"{ms:,}"
        raise Inconsistent("Missing successful durations")


def encode(periods):
    require(digest(PLAN.read_bytes()) == PLAN_SHA256, "Changed scheduling plan")
    require(
        (ledger.VERSION, ledger.LIMIT, ledger.UNITS, ledger.MAX_INPUT)
        == (TARIFF, 1_000_000_000, 10_000_000, 262_144),
        "Changed Decision tariff",
    )
    require(sum(item.units for item in periods) <= ledger.LIMIT, "Excess exposure")
    rows = [item.public(*span) for item, span in zip(periods, PERIODS, strict=True)]
    proof = dict(
        schema="funatlas-decision-pace-1",
        plan_sha256=PLAN_SHA256,
        tariff=TARIFF,
        date_utc=DAY,
        periods=rows,
    )
    return canonical(proof) + b"\n"


def collect(path):
    """Reconcile the shared balance in one snapshot without selecting identities or payloads."""
    bounds = [(utc(start) * NS, utc(end) * NS) for start, end in PERIODS]
    require(time.time_ns() >= bounds[-1][1], "Fixed window still open")
    ledger.check_path(path)
    periods = [Counts() for _ in bounds]
    with snapshot(path) as db:
        accounts = db.execute("SELECT id,version,cap,used,stopped FROM account").fetchall()
        require(len(accounts) == 1, "Missing or ambiguous Decision account")
        ident, version, cap, used, stopped = accounts[0]
        require(
            all(type(n) is int for n in (ident, cap, used, stopped))
            and ident == 1
            and version == TARIFF
            and cap == ledger.LIMIT
            and 0 <= used <= cap
            and stopped in (0, 1),
            "Unexpected Decision account or tariff",
        )
        total = 0
        for ts, status, units, ms in db.execute("SELECT ts,status,units,elapsed_ms FROM calls"):
            require(
                type(ts) is int
                and ts > 0
                and type(units) is int
                and (0 < units <= ledger.MAX_INPUT if status == "ok" else units == ledger.MAX_INPUT)
                and (
                    ms is None
                    if status == "pending"
                    else final_status(status) and type(ms) is int and ms >= 0
                ),
                "Invalid Decision timing, status or charge",
            )
            total += units
            if not bounds[0][0] <= ts < bounds[-1][1]:
                continue
            for item, (start, end) in zip(periods, bounds, strict=True):
                if start <= ts < end:
                    require(status != "pending", "A study reservation is still pending")
                    item.status[status] += 1
                    item.units += units
                    if status == "ok":
                        item.input_tokens += units
                        item.ok_ms[ms] += 1
                    break
        require(total == used, "Decision balance does not reconcile")
    return encode(periods)


def summarize(data):
    """Verify the entire public format and pool duration counts before computing quantiles."""
    periods = [
        Counts(
            Counter(row["status"]),
            Counter(dict(row["ok_ms"])),
            row["confirmed_input_tokens"],
            row["units"],
        )
        for row in ledger.decode(data)["periods"]
    ]
    require(data == encode(periods), "Changed scheduling aggregate or window boundaries")
    windows = {}
    for label, (start, end) in WINDOWS.items():
        merged = Counts()
        for item, (a, b) in zip(periods, PERIODS, strict=True):
            if start <= a and b <= end:
                merged.status.update(item.status)
                merged.ok_ms.update(item.ok_ms)
                merged.input_tokens += item.input_tokens
                merged.units += item.units
        windows[label] = merged
    require(windows["Short reference"].ok > 0, "Missing short reference")
    return windows


def seconds(label):
    start, end = WINDOWS[label]
    return utc(end) - utc(start)


def render(data):
    windows = summarize(data)
    fixed = windows["Fixed window"]
    short = windows["Short reference"]
    cold = windows["Cold pilot"]
    warm = windows["Prewarmed pilot"]
    rate = fixed.ok / seconds("Fixed window")
    # Round the required count up, never the observed rate.
    target = 11 * short.ok * seconds("Fixed window")
    divisor = 10 * seconds("Short reference")
    minimum = (target + divisor - 1) // divisor
    speed = fixed.ok >= minimum
    exposure = 4 * fixed.held <= ledger.UNITS

    def change(label):
        other = windows[label].ok
        return f"{rate * seconds(label) / other - 1:+.2%}" if other else "undefined"

    rates, costs = [], []
    for label, item in windows.items():
        duration = seconds(label)
        mean, p95 = item.latency()
        rates.append(
            f"| {label} | {'–'.join(WINDOWS[label])} | {duration} | {item.status.total():,} | "
            f"{item.ok:,} | {item.ok / duration:.3f} | {item.status['http-429']:,} | "
            f"{mean} | {p95} |"
        )
        costs.append(
            f"| {label} | {item.input_tokens:,} | {ledger.usd(item.input_tokens)} | "
            f"{item.status.total() - item.ok:,} | {ledger.usd(item.held)} | "
            f"{ledger.usd(item.units)} |"
        )
    verdict = (
        "Both criteria passed. Monitor longer runs before relying on this rate."
        if speed and exposure
        else "The fixed window failed the combined test."
    )
    return f"""# How fast could Google Decision screen the queue?

Across all jobs, **{fixed.ok:,} valid answers in 900 seconds** gave
**{rate:.3f} answers per second**, a change of **{change("Short reference")}** from the
five-minute reference. Unsuccessful attempts added **USD {ledger.usd(fixed.held)}**
in reservations. {verdict}

The [plan](../../../research/data_recovery/pace-plan.md) fixed the interval
and both criteria before 12:13 UTC. Applying them before rounding required
at least {minimum:,} valid answers and at most nine unsuccessful attempts.

| Criterion | Observed | Result |
| --- | ---: | --- |
| At least 10% faster than the short reference | {change("Short reference")} | {"Pass" if speed else "Fail"} |
| At most USD 0.25 in new failed reservations | USD {ledger.usd(fixed.held)} | {"Pass" if exposure else "Fail"} |

## What changed across the trials?

All times are UTC on 16 December 2026. Each interval includes its start and
excludes its end. The plan leaves one second between the short reference
and the cold pilot. Each row includes all cooperating workers.

| Interval | UTC | Seconds | Calls | Valid | Valid/s | HTTP 429 | Mean ms | p95 ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
{chr(10).join(rates)}

* The short reference had 50 workers across seven jobs with a shared
  75 ms minimum delay and an input size adjustment. Relative to the ten
  minutes immediately before that reference, the fixed rate changed by
  **{change("Earlier reference")}**.
* The failed cold pilot at commit `dffb457` fetched credentials during
  dispatch. Across all jobs we saw {cold.ok / seconds("Cold pilot"):.3f} valid answers per second
  and {cold.status["http-429"]:,} HTTP 429 responses. The
  [prewarmed pilot](../../../research/data_recovery/pace_trial.py) fetched
  credentials before scheduling each group. We saw
  {warm.ok / seconds("Prewarmed pilot"):.3f} valid answers per second and {warm.status["http-429"]:,} HTTP 429 responses
  in that interval. Both exploratory windows retain interruptions, retries
  and recovery. Worker counts and minimum delays also varied. This
  comparison cannot identify what caused the initial burst.
* The fixed trial added 32 workers with a 26 ms minimum and a proportional
  byte delay on the same clock. The ten minutes directly before 12:13
  overlap the prewarmed pilot and include the new group's startup.
  Against that mixed interval the fixed rate changed by
  **{change("Before fixed window")}**. This sensitivity check does not enter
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
{chr(10).join(costs)}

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

The aggregate has SHA-256 `{digest(data)}`. The operator can recheck
it with `--prepare` against the private ledger after the windows close
and all included attempts settle. This reads accounting and timing
metadata only. Use `--write` to rebuild this page from public data.
"""


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--prepare", action="store_true", help="seal private ledger totals once")
    mode.add_argument("--write", action="store_true", help="render public data as Markdown")
    mode.add_argument("--check", action="store_true", help="verify the public report offline")
    args = cli.parse_args(argv)
    try:
        for path in (EVIDENCE, REPORT):
            require(
                path.resolve() == path.absolute()
                and (not path.exists() or (path.is_file() and path.stat().st_nlink == 1)),
                "Linked or invalid study file",
            )
        if args.prepare:
            data = collect(ledger.LEDGER)
            summarize(data)
            if not EVIDENCE.exists():
                with EVIDENCE.open("xb") as stream:
                    stream.write(data)
            require(EVIDENCE.read_bytes() == data, "Different scheduling aggregate already sealed")
            print(EVIDENCE.name)
        else:
            page = render(EVIDENCE.read_bytes()).encode()
            if args.write:
                REPORT.write_bytes(page)
            require(REPORT.read_bytes() == page, "Changed scheduling report")
            print(REPORT.name)
    except Inconsistent as error:
        print(str(error))
        return 1
    except (
        OSError,
        sqlite3.Error,
        ValueError,
        LookupError,
        TypeError,
        RecursionError,
        OverflowError,
    ):
        print("Scheduling evidence verification failed")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
