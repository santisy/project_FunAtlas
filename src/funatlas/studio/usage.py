"""Read-only cost estimates for the local design meter under the 2026-12-14 tariff."""

import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from ..flash import MODEL
from .billing import FINGERPRINT, SCALE, peak_units
from .design_model import METER

# One short aggregate query avoids reading questions, input digests or individual completions.
SUMMARY = """
SELECT substr(utc,1,13) AS hour_utc, stage, model, fingerprint, finish, count(*),
       sum(amount), sum(prompt), sum(cached), sum(generated)
FROM requests WHERE utc >= ? AND utc < ?
GROUP BY hour_utc, stage, model, fingerprint, finish
"""


def instant(value: str) -> datetime:
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None:
        if len(value) != 10:
            raise ValueError("Use a UTC date or a timestamp with a time zone")
        stamp = stamp.replace(tzinfo=UTC)
    return stamp.astimezone(UTC)


def peak(hour: datetime, holidays: set[date]) -> bool:
    local = hour.astimezone(UTC) + timedelta(hours=8)
    return (
        local.weekday() < 5
        and local.date() not in holidays
        and (9 <= local.hour < 12 or 14 <= local.hour < 18)
    )


def token_charges(prompt: int, hit: int, output: int, *, at_peak: bool) -> Counter[str]:
    """Split a single tariff period into additive integer charges and a cache comparison."""
    divisor = 1 if at_peak else 2
    cached = peak_units(hit, hit, 0) // divisor
    return Counter(
        input_miss_cny=peak_units(prompt - hit, 0, 0) // divisor,
        input_hit_cny=cached,
        output_cny=peak_units(0, 0, output) // divisor,
        cache_savings_cny=peak_units(hit, 0, 0) // divisor - cached,
    )


def token_costs(charges: Counter[str], estimate: int) -> dict[str, float]:
    result = {k: charges[k] for k in ("input_miss_cny", "input_hit_cny", "output_cny")}
    if sum(result.values()) != estimate:
        raise ValueError("Token charges do not match the estimate")
    result["cache_savings_cny"] = charges["cache_savings_cny"]
    result["uncached_equivalent_cny"] = estimate + charges["cache_savings_cny"]
    return {k: n / SCALE for k, n in result.items()}


def display(values: Counter[str]) -> dict[str, int | float | None]:
    return {
        "returned": values["returned"],
        "estimated_cny": values["estimated"] / SCALE,
        "non_stop": values["non_stop"],
        "non_stop_cny": values["non_stop_cost"] / SCALE,
        "prompt_tokens": values["prompt"],
        "cached_tokens": values["cached"],
        "cached_share": round(values["cached"] / values["prompt"], 6) if values["prompt"] else None,
        "generated_tokens": values["generated"],
        "unpriced_returns": values["unpriced"],
        "unresolved": values["unresolved"],
        "unresolved_reservation_cny": values["reserved"] / SCALE,
    }


def report(
    start: datetime, end: datetime, holidays: set[date], path: Path = METER
) -> dict[str, Any]:
    if start.tzinfo is None or end.tzinfo is None or end <= start:
        raise ValueError("Use an increasing interval with time zones")
    begin, stop = (x.astimezone(UTC).isoformat() for x in (start, end))
    if path.is_symlink() or path.parent.is_symlink():
        raise ValueError("Use a private usage ledger")
    stages: dict[str, Counter[str]] = defaultdict(Counter)
    total: Counter[str] = Counter()
    charges: Counter[str] = Counter()
    if path.exists():
        try:
            uri = path.absolute().as_uri() + "?mode=ro"
            with closing(sqlite3.connect(uri, uri=True, timeout=10)) as db:
                rows = db.execute(SUMMARY, (begin, stop)).fetchall()
        except sqlite3.Error as e:
            raise ValueError("Cannot read the local design meter") from e
        for hour, stage, model, fingerprint, finish, count, amount, prompt, hit, output in rows:
            values = stages[stage]
            if model is None:
                values.update(unresolved=count, reserved=amount)
                continue
            values["returned"] += count
            if model != MODEL or fingerprint != FINGERPRINT:
                values["unpriced"] += count
                continue
            if peak_units(prompt, hit, output) != amount:
                raise ValueError("The metered amount does not match the pinned tariff")
            at_peak = peak(instant(hour + ":00Z"), holidays)
            estimate = amount if at_peak else amount // 2
            charges.update(token_charges(prompt, hit, output, at_peak=at_peak))
            values.update(prompt=prompt, cached=hit, generated=output, estimated=estimate)
            if finish != "stop":
                values.update(non_stop=count, non_stop_cost=estimate)
    for group in stages.values():
        total.update(group)
    return {
        "start_utc": begin,
        "end_utc_exclusive": stop,
        "pricing": "Flash 2026-12-14 at local request start. Estimates exclude unresolved and unpriced calls.",
        "holiday_overrides_china": sorted(str(day) for day in holidays),
        "ledger_present": path.exists(),
        "total": display(total),
        "token_costs": token_costs(charges, total["estimated"]),
        "stages": {
            k: display(v)
            for k, v in sorted(stages.items(), key=lambda x: (-x[1]["estimated"], x[0]))
        },
    }
