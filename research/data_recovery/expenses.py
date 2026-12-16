"""Reconcile cumulative Decision 2 and data05-* Flash spending offline."""

import argparse
import json
import re
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing, contextmanager
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path

from funatlas.studio import usage
from funatlas.studio.billing import charged
from funatlas.studio.design_model import METER
from scripts.studio.field import decision_ledger as decision

from . import receipts

VERSION = "data-recovery-expenses-v1"
OUTPUT = Path(__file__).with_name("expenses.json")


class Inconsistent(ValueError):
    """Only fixed, public diagnostics may reach the CLI."""


def require(condition, message):
    if not condition:
        raise Inconsistent(message)


def uri(path):
    require(path.resolve() == path.absolute() and path.is_file(), "Missing or linked ledger")
    return path.absolute().as_uri() + "?mode=ro"


@contextmanager
def snapshot(path):
    with closing(sqlite3.connect(uri(path), uri=True, timeout=30)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("BEGIN")
        yield db


def latency(values):
    """Nearest ranks over confirmed calls only, in milliseconds."""
    if not values:
        return {"p50": None, "p95": None}
    values.sort()
    return {f"p{p}": values[(len(values) * p - 1) // 100] for p in (50, 95)}


def identity(key, stage, width):
    require(re.fullmatch("[0-9a-f]{64}", key), "Invalid request digest")
    require(len(stage) <= width and re.fullmatch(r"[a-z0-9-]+", stage), "Invalid stage")


def failure(status):
    return status == "unsettled" or re.fullmatch(r"http-[1-5][0-9]{2}", status)


@dataclass
class Decision:
    status: Counter = field(default_factory=Counter)
    ms: list = field(default_factory=list)
    tokens: int = 0
    retries: int = 0

    def summary(self):
        attempts = self.status.total()
        held = (attempts - self.status["ok"]) * decision.MAX_INPUT
        return {
            "attempts": attempts,
            "status": dict(self.status),
            "retry_attempts": self.retries,
            "confirmed_input_tokens": self.tokens,
            "estimated_usd": decision.usd(self.tokens),
            "reserved_usd": decision.usd(held),
            "upper_usd": decision.usd(self.tokens + held),
            "confirmed_latency_ms": latency(self.ms),
        }


def google(path):
    total, stages = Decision(), defaultdict(Decision)
    seal = sha256()
    previous = {}
    with snapshot(path) as db:
        account = db.execute("SELECT version,cap,used,stopped FROM account WHERE id=1").fetchone()
        require(
            account
            and account["version"] == decision.VERSION
            and account["cap"] == decision.LIMIT == 100 * decision.UNITS
            and account["stopped"] in (0, 1),
            "Unexpected Decision account or tariff",
        )
        for row in db.execute("SELECT * FROM calls ORDER BY id"):
            key, stage, status = row["digest"], row["stage"], row["status"]
            identity(key, stage, 36)
            retry = key in previous
            require(not retry or previous[key].startswith("http-"), "Duplicate Decision request")
            previous[key] = status
            units, ms = row["units"], row["elapsed_ms"]
            require(
                (ms is None if status == "pending" else type(ms) is int and ms >= 0)
                and type(units) is int
                and type(row["ts"]) is int
                and row["ts"] > 0,
                "Invalid Decision metadata",
            )
            if status == "ok":
                decision.receipt(row)
            else:
                require(
                    (status in {"pending", "invalid"} or failure(status))
                    and units == decision.MAX_INPUT,
                    "Invalid Decision reservation",
                )
                raw = row["content"]
                require(
                    (status == "invalid" or raw is None)
                    and row["checksum"] == (sha256(raw).hexdigest() if raw else None),
                    "Invalid Decision hold",
                )
            seal.update(
                receipts.canonical([key, stage, status, units, row["ts"], ms, row["checksum"]])
            )
            for group in (total, stages[stage]):
                group.status[status] += 1
                group.retries += retry
                if status == "ok":
                    group.tokens += units
                    group.ms.append(ms)
    upper = total.tokens + (total.status.total() - total.status["ok"]) * decision.MAX_INPUT
    require(upper == account["used"] <= decision.LIMIT, "Decision balance mismatch")
    return {
        "tariff": decision.VERSION,
        "limit_usd": decision.usd(decision.LIMIT),
        "remaining_usd": decision.usd(decision.LIMIT - upper),
        "stopped": bool(account["stopped"]),
        "distinct_requests": len(previous),
        "receipts_sha256": seal.hexdigest(),
        "total": total.summary(),
        "stages": {name: group.summary() for name, group in stages.items()},
    }


@contextmanager
def paired_rows(cache_path, meter_path):
    """Pin the cache before releasing the live meter. Keep only scoped meter fields in RAM."""
    with (
        snapshot(cache_path) as db,
        closing(sqlite3.connect(":memory:", uri=True, timeout=30)) as copy,
    ):
        copy.row_factory = sqlite3.Row
        copy.execute("PRAGMA trusted_schema=OFF")
        copy.execute("PRAGMA temp_store=MEMORY")
        copy.execute("ATTACH DATABASE ? AS meter", (uri(meter_path),))
        copy.execute("BEGIN")
        # Pin both snapshots together even if the meter allows concurrent WAL writes.
        copy.execute("SELECT 1 FROM meter.sqlite_schema WHERE name='requests'").fetchone()
        cached = db.execute("SELECT * FROM calls ORDER BY key")
        copy.execute(
            """CREATE TABLE main.scoped AS
            SELECT digest, stage, utc, amount, model, fingerprint, prompt, cached, generated, ms, finish
            FROM meter.requests WHERE stage GLOB ?""",
            (receipts.STAGES + "*",),
        )
        copy.commit()
        copy.execute("DETACH DATABASE meter")
        try:
            copy.execute("CREATE UNIQUE INDEX by_digest ON scoped(digest)")
        except sqlite3.IntegrityError:
            raise Inconsistent("Repeated Flash meter digest") from None
        yield cached, copy.execute("SELECT * FROM scoped ORDER BY digest")


@dataclass
class Flash:
    status: Counter = field(default_factory=Counter)
    ms: list = field(default_factory=list)
    tariffs: dict = field(default_factory=lambda: {"peak": Counter(), "off_peak": Counter()})
    held: int = 0
    metered: int = 0

    def summary(self):
        charges = Counter()
        periods = {}
        for name, amounts in self.tariffs.items():
            charges.update(amounts)
            periods[name] = {
                **usage.display(amounts),
                "input_miss_tokens": amounts["prompt"] - amounts["cached"],
                "token_costs": usage.token_costs(amounts, amounts["estimated"]),
            }
        charges.update(unresolved=self.status.total() - len(self.ms), reserved=self.held)
        return {
            "requests": self.status.total(),
            "meter_entries": self.metered,
            "status": dict(self.status),
            **usage.display(charges),
            "input_miss_tokens": charges["prompt"] - charges["cached"],
            "token_costs": usage.token_costs(charges, charges["estimated"]),
            "by_tariff": periods,
            "confirmed_latency_ms": latency(self.ms),
        }


def flash_charge(row, meter):
    """The cache stores a fixed off-peak quote. The meter records peak units at all times."""
    require(meter is not None, "Missing Flash meter entry")
    reply = receipts.unpack(row)
    tokens = reply.usage
    prompt, cached, output = (
        tokens.prompt_tokens,
        tokens.prompt_cache_hit_tokens,
        tokens.completion_tokens,
    )
    require(
        reply.requested_at.tzinfo is not None
        and usage.instant(meter["utc"]) <= reply.requested_at
        and (meter["model"], meter["fingerprint"], meter["finish"], meter["ms"])
        == (reply.model, reply.fingerprint, reply.finish, reply.ms)
        and (meter["prompt"], meter["cached"], meter["generated"]) == (prompt, cached, output)
        and meter["amount"] == charged(reply) == 2 * row["units"],
        "Flash receipt and meter disagree",
    )
    at_peak = usage.peak(reply.requested_at, set())
    charges = usage.token_charges(prompt, cached, output, at_peak=at_peak)
    estimate = meter["amount"] if at_peak else row["units"]
    charges.update(
        returned=1,
        prompt=prompt,
        cached=cached,
        generated=output,
        estimated=estimate,
        non_stop=int(reply.finish != "stop"),
        non_stop_cost=estimate if reply.finish != "stop" else 0,
    )
    return "peak" if at_peak else "off_peak", charges


def flash_hold(row, meter):
    pending = row["status"] == "pending"
    require(
        (pending or failure(row["status"]))
        and row["raw"] is None
        and row["response_hash"] is None
        and row["units"] == 0,
        "Invalid Flash hold",
    )
    # A cache reservation precedes metering. The meter can also settle before the cache.
    if meter is None or meter["model"] is not None:
        require(pending, "Unmatched Flash hold")
    else:
        require(
            meter["amount"] == row["reservation"]
            and all(
                meter[k] is None
                for k in ("fingerprint", "prompt", "cached", "generated", "ms", "finish")
            ),
            "Flash reservation mismatch",
        )


def flash(cache_path, meter_path):
    total, stages = Flash(), defaultdict(Flash)
    seal = sha256()
    with paired_rows(cache_path, meter_path) as (cached, metered):
        current = next(metered, None)
        for row in cached:
            key, stage, status = row["key"], row["stage"], row["status"]
            identity(key, stage, 38)
            require(
                key == row["body"] and type(row["reservation"]) is int and row["reservation"] > 0,
                "Invalid Flash cache key or reservation",
            )
            meter = None
            if current is not None and current["digest"] == key:
                meter = current
                current = next(metered, None)
                require(meter["stage"] == receipts.STAGES + stage, "Flash stage mismatch")
            if status == "complete":
                tariff, charges = flash_charge(row, meter)
            else:
                flash_hold(row, meter)
            seal.update(
                receipts.canonical(
                    [
                        key,
                        stage,
                        status,
                        row["units"],
                        row["reservation"],
                        row["response_hash"],
                        list(meter) if meter else None,
                    ]
                )
            )
            for group in (total, stages[stage]):
                group.status[status] += 1
                group.metered += meter is not None
                if status == "complete":
                    group.tariffs[tariff].update(charges)
                    group.ms.append(meter["ms"])
                else:
                    group.held += row["reservation"]
        require(current is None, "Unmatched Flash meter entry")
    return {
        "tariff": "Flash 2026-12-14 at receipt request start, no holiday overrides",
        "stage_prefix": receipts.STAGES,
        "distinct_requests": total.status.total(),
        "receipts_sha256": seal.hexdigest(),
        "total": total.summary(),
        "stages": {name: group.summary() for name, group in stages.items()},
    }


def build():
    google_report = google(decision.LEDGER)
    flash_report = flash(receipts.DB, METER)
    statuses = Counter(google_report["total"]["status"]) + Counter(flash_report["total"]["status"])
    return {
        "schema": VERSION,
        "ready": not (statuses["pending"] or statuses["invalid"]),
        "decision": google_report,
        "flash": flash_report,
    }


def record(data):
    require(not OUTPUT.is_symlink(), "Refusing linked output")
    if OUTPUT.exists():
        require(OUTPUT.read_bytes() == data, "Different expenses already recorded")
    else:
        with OUTPUT.open("xb") as stream:
            stream.write(data)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--final", action="store_true", help="fail on pending or invalid receipts")
    parser.add_argument("--record", action="store_true", help="seal a final expenses.json")
    args = parser.parse_args(argv)
    try:
        require(not args.record or args.final, "--record requires --final")
        result = build()
        data = receipts.canonical(result)
        if args.record and result["ready"]:
            record(data + b"\n")
    except Inconsistent as error:
        print(json.dumps({"schema": VERSION, "ready": False, "error": str(error)}))
        return 1
    except (
        OSError,
        sqlite3.Error,
        ValueError,
        LookupError,
        TypeError,
        AttributeError,
        RecursionError,
        OverflowError,
    ):
        print(
            json.dumps(
                {
                    "schema": VERSION,
                    "ready": False,
                    "error": "Ledger or receipt verification failed",
                }
            )
        )
        return 1
    print(data.decode())
    return int(args.final and not result["ready"])


if __name__ == "__main__":
    raise SystemExit(main())
