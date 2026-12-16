"""Price returned tokens at request start and keep reservations separate."""

import json
import sqlite3
from contextlib import closing
from datetime import UTC, date, datetime
from types import SimpleNamespace

import pytest

from funatlas.flash import MODEL, Completion
from funatlas.studio import cli, usage
from funatlas.studio.billing import FINGERPRINT, peak_units
from funatlas.studio.design_model import DesignModel
from funatlas.studio.usage import instant, peak, report
from scripts.studio.field.allocation import allocate, receipt_totals
from scripts.studio.field.costs import genres_for_requests, token_breakdown


def test_public_pipeline_costs_sum_by_stage_and_count_partial_returns():
    def entry(n, hour, finish):
        return Completion(
            model=MODEL,
            fingerprint=FINGERPRINT,
            input_sha256=str(n) * 64,
            requested_at=datetime(2026, 12, 15, hour, tzinfo=UTC),
            ms=1,
            finish=finish,
            usage=dict(prompt_tokens=30, prompt_cache_hit_tokens=20, completion_tokens=5),
            content="",
        )

    rows = [entry(1, 0, "stop"), entry(2, 1, "length"), entry(3, 4, "stop")]
    calls = {r.input_sha256: r for r in rows}
    stages = dict(zip(calls, ("extraction", "entailment", "entailment"), strict=True))
    totals = receipt_totals(calls, stages)
    assert totals["estimated_cny"] == 0.0001216
    assert totals["truncated_cny"] == 0.0000608
    assert totals["truncated"] == 1 and totals["unique_requests"] == 3
    assert totals["by_stage"]["entailment"]["estimated_cny"] == 0.0000912
    assert totals["by_stage"]["extraction"]["truncated"] == 0
    sample = dict(zip(calls, ("steam", "steam", "depth"), strict=True))
    pipeline = receipt_totals(calls, stages, samples=sample)
    assert token_breakdown(calls, pipeline["estimated_cny"]) == {
        "input_miss_cny": 0.0000400,
        "input_hit_cny": 0.0000016,
        "output_cny": 0.0000800,
        "cache_savings_cny": 0.0000784,
        "uncached_equivalent_cny": 0.0002000,
    }
    by_sample = pipeline["by_sample"]
    assert by_sample["steam"]["truncated"] == 1
    assert by_sample["steam"]["estimated_cny"] == 0.0000912
    assert by_sample["depth"]["unique_requests"] == 1
    with pytest.raises(ValueError, match="sampling costs"):
        receipt_totals(calls, stages, samples={})
    with pytest.raises(ValueError, match="attribution"):
        receipt_totals(calls, {})
    with pytest.raises(ValueError, match="do not reconcile"):
        token_breakdown(calls, 0)


def test_billed_parent_attempts_and_shared_batches_are_not_lost(tmp_path):
    def ledger(name, *rows):
        (tmp_path / (name + ".jsonl")).write_text("".join(json.dumps(r) + "\n" for r in rows))

    plans = {
        (1, "steam"): dict(stage="steam", batches=["a"], receipt_rows=3),
        (1, "supplement"): dict(stage="supplement", batches=["b"], receipt_rows=1),
    }
    ledger(
        "receipts",
        {"batch": "a", "calls": [{"input_sha256": "one"}]},
        {"entailment": {"input_sha256": "parent"}},
        {"entailment": {"input_sha256": "child"}},
        {"batch": "b", "calls": [{"input_sha256": "two"}]},
    )
    (tmp_path / "decisions.tsv").write_text(
        "app\tstage\tkey\tcheck\tverifier\n1\tsteam\tk\t\tchild\n1\tsupplement\tr\t\t\n"
    )
    ledger("refinement")
    ledger("admission", {"input_sha256": "check", "judgments": [["k", "pass"], ["r", "pass"]]})
    ledger("precision", {"key": "r", "checks": [{"calls": [{"input_sha256": "final"}]}]})
    stages = dict.fromkeys(["one", "two", "parent", "child", "check", "final"], "step")
    stages["link"] = "chronology"
    assert allocate(tmp_path, plans, stages) == {
        "one": "steam",
        "two": "supplement",
        "parent": "steam",
        "child": "steam",
        "check": "shared",
        "final": "supplement",
        "link": "chronology",
    }
    for plan in plans.values():
        plan["app"] = 1
    stages["other"] = "comparisons"
    ledger("chronology", dict(change="c", calls=[{"input_sha256": "link"}]))
    ledger("comparisons", dict(app=1, calls=[{"input_sha256": "other"}]))
    pack = SimpleNamespace(genres={1: "puzzle", 2: "arcade"}, apps={"c": 2})
    groups = genres_for_requests(tmp_path, plans, stages, pack)
    assert groups == {k: "arcade" if k == "link" else "puzzle" for k in stages}
    plans[1, "supplement"]["app"] = 2
    groups = genres_for_requests(tmp_path, plans, stages, pack)
    assert groups["check"] == "shared" and groups["final"] == "arcade"
    plans[1, "steam"]["receipt_rows"] = 2
    plans[1, "supplement"]["receipt_rows"] = 2
    with pytest.raises(ValueError, match="another sample"):
        allocate(tmp_path, plans, stages)
    plans[1, "steam"]["receipt_rows"] = 1
    plans[1, "supplement"]["receipt_rows"] = 1
    with pytest.raises(ValueError, match="Misaligned"):
        allocate(tmp_path, plans, stages)


@pytest.mark.parametrize(
    ("hour", "price"),
    [(0, False), (1, True), (3, True), (4, False), (5, False), (6, True), (9, True), (10, False)],
)
def test_tariff_boundary(hour, price):
    workday = datetime(2026, 12, 15, hour, tzinfo=UTC)
    assert peak(workday, set()) is price
    assert not peak(workday, {workday.date()})
    assert not peak(workday.replace(day=13), set())


def test_private_meter_aggregates_incomplete_and_cache_charges(tmp_path):
    path = tmp_path / "usage.sqlite3"
    start, end = instant("2026-12-15"), instant("2026-12-15T02:00:00Z")
    assert instant("2026-12-15T08:00+08:00") == start
    empty = report(start, end, set(), path)
    assert not empty["ledger_present"] and not path.exists()
    assert not any(empty["token_costs"].values())
    DesignModel(None, path)
    unit = peak_units(30, 20, 5)
    with closing(sqlite3.connect(path)) as db, db:
        for i, (hour, model, finish) in enumerate(
            [
                (0, MODEL, "stop"),
                (1, MODEL, "length"),
                (1, None, None),
                (1, "old", "stop"),
                (2, MODEL, "stop"),
            ]
        ):
            db.execute(
                """INSERT INTO requests(id,utc,stage,digest,amount,model,fingerprint,prompt,cached,generated,finish)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    str(i),
                    start.replace(hour=hour).isoformat(),
                    "example",
                    "private",
                    unit,
                    model,
                    FINGERPRINT,
                    30,
                    20,
                    5,
                    finish,
                ),
            )
    before = path.read_bytes()
    result = report(start, end, set(), path)
    assert before == path.read_bytes()
    assert "private" not in json.dumps(result)
    assert result["token_costs"] == {
        "input_miss_cny": 0.0000300,
        "input_hit_cny": 0.0000012,
        "output_cny": 0.0000600,
        "cache_savings_cny": 0.0000588,
        "uncached_equivalent_cny": 0.0001500,
    }
    assert (
        result["total"]
        == result["stages"]["example"]
        == {
            "returned": 3,
            "unresolved": 1,
            "unpriced_returns": 1,
            "non_stop": 1,
            "prompt_tokens": 60,
            "cached_tokens": 40,
            "cached_share": 0.666667,
            "generated_tokens": 10,
            "estimated_cny": 0.0000912,
            "unresolved_reservation_cny": 0.0000608,
            "non_stop_cny": 0.0000608,
        }
    )
    holidays = report(start, end, {date(2026, 12, 15)}, path)
    assert holidays["total"]["estimated_cny"] == 0.0000608
    assert holidays["token_costs"]["cache_savings_cny"] == 0.0000392
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE requests SET amount=0 WHERE id='1'")
    with pytest.raises(ValueError, match="tariff"):
        report(start, end, set(), path)


def test_usage_cli_never_needs_a_database_or_key(monkeypatch, capsys):
    monkeypatch.setattr(cli, "Settings", lambda: pytest.fail("unexpected service config"))
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.setattr(
        usage,
        "report",
        lambda a, b, c: dict(start=a.isoformat(), hours=(b - a).total_seconds() / 3600),
    )
    monkeypatch.setattr("sys.argv", ["funatlas-studio", "usage", "--day", "2026-12-15"])
    cli.main()
    assert json.loads(capsys.readouterr().out) == {
        "start": "2026-12-15T00:00:00+00:00",
        "hours": 24,
    }
    monkeypatch.setattr("sys.argv", ["funatlas-studio", "usage", "--until", "2026-12-15"])
    with pytest.raises(SystemExit):
        cli.main()


def test_reject_bad_intervals_and_links(tmp_path):
    with pytest.raises(ValueError, match="time zone"):
        instant("2026-12-15T09:00")
    with pytest.raises(ValueError, match="interval"):
        report(instant("2026-12-15"), instant("2026-12-14"), set())
    with pytest.raises(ValueError, match="token"):
        peak_units(1, 2, 3)
    with pytest.raises(ValueError, match="Token charges"):
        usage.token_costs(usage.token_charges(1, 1, 0, at_peak=False), 0)
    target = tmp_path / "alias"
    target.symlink_to(tmp_path / "missing")
    with pytest.raises(ValueError, match="private"):
        report(instant("2026-12-15"), instant("2026-12-16"), set(), target)
