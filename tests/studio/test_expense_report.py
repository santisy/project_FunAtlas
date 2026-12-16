"""Exercise the public cost report with synthetic aggregates and no individual receipts."""

import json
from collections import Counter
from xml.etree import ElementTree as ET

import pytest

from research.data_recovery import expense_report as report
from research.data_recovery import expenses


def flash(*periods, held=0):
    """One peak response costs 5,420 units. Its unfinished off-peak counterpart costs 2,710."""
    calls = expenses.Flash(metered=len(periods) + held, held=held * 10000)
    if held:
        calls.status["unsettled"] = held
    for period in periods:
        peak = period == "peak"
        charges = expenses.usage.token_charges(20, 5, 3, at_peak=peak)
        charges.update(
            returned=1,
            prompt=20,
            cached=5,
            generated=3,
            estimated=5420 if peak else 2710,
            non_stop=int(not peak),
            non_stop_cost=0 if peak else 2710,
        )
        calls.tariffs[period].update(charges)
        calls.status["complete"] += 1
        calls.ms.append(37)
    return calls.summary()


@pytest.fixture
def aggregate():
    return dict(
        schema=expenses.VERSION,
        ready=True,
        decision=dict(
            distinct_requests=2,
            limit_usd="PRIVATE-LIMIT",
            remaining_usd="PRIVATE-BALANCE",
            total=expenses.Decision(Counter({"ok": 2, "http-429": 1}), [30, 40], 100, 1).summary(),
            stages={
                "older-100": expenses.Decision(
                    Counter({"ok": 1, "http-429": 1}), [30], 75, 1
                ).summary(),
                "alternate": expenses.Decision(Counter(ok=1), [40], 25).summary(),
            },
        ),
        flash=dict(
            receipts_sha256="PRIVATE-SEAL",
            distinct_requests=3,
            total=flash("peak", "off_peak", held=1),
            stages={
                "literal-claim": flash("peak"),
                "clause-review": flash("off_peak"),
                "later-stage": flash(held=1),
            },
        ),
    )


def test_totals_preserve_receipt_tariffs_retries_and_reservations(aggregate):
    text, chart = report.render(aggregate)
    assert "| `older-100` | Older reviews | 2 | 1 | 1 | 1 | 0.0000075 | 0.0262144 |" in text
    assert "| `alternate` | Alternate passages | 1 | 1 | 0 | 0 | 0.0000025 | 0.0000000 |" in text
    assert "| Decision 2 (USD) | 1 | 0.0000100 | 0.0262144 | 0.0262244 |" in text
    assert "| Flash (CNY) | 1 | 0.00008130 | 0.00010000 | 0.00018130 |" in text
    assert "| **Total** | All | 3 | 2 | 1 | 1 | 0.00008130 | 0.00010000 |" in text
    assert "| `later-stage` | Other requests | 1 | 0 | 0 | 1 | 0.00000000 | 0.00010000 |" in text
    assert "| Peak | 1 | 0.00005420 |" in text
    assert "| Off-peak | 1 | 0.00002710 |" in text
    assert "| Cached input | 10 | 0.00000030 |" in text
    assert "| Uncached input | 30 | 0.00004500 |" in text
    assert "| Generated output | 6 | 0.00003600 |" in text
    assert "10 of 40 input tokens (25.0%)" in chart
    assert "0.00002710 CNY for 1 unfinished" in chart
    assert "PRIVATE" not in text + chart
    assert "href=" not in chart and "<script" not in chart
    root = ET.fromstring(chart)
    assert root.attrib["role"] == "img"
    for label in root.attrib["aria-labelledby"].split():
        assert root.find(f".//*[@id='{label}']").text
    assert (
        max(int(t.attrib["y"]) for t in root.findall(".//{*}text"))
        < int(root.attrib["height"]) - 15
    )
    for currency, shares in [("USD", [0.75, 0.25]), ("CNY", [2 / 3, 1 / 3])]:
        bars = root.findall(f".//{{*}}rect[@data-currency='{currency}']")
        assert [float(r.attrib["width"]) / 223 for r in bars] == pytest.approx(shares)


def test_empty_usage_and_holds_have_no_share_or_fabricated_charge(aggregate):
    aggregate["decision"].update(
        distinct_requests=0, total=expenses.Decision().summary(), stages={}
    )
    aggregate["flash"].update(
        distinct_requests=1, total=flash(held=1), stages={"reread": flash(held=1)}
    )
    text, chart = report.render(aggregate)
    assert "| 1 | 0.00000000 | — | 0.00010000 |" in text
    assert "%" not in chart
    assert "0.00010000 CNY reserved" in chart


def test_shared_workflows_sum_stages_once_and_keep_the_appendix(aggregate):
    decision = aggregate["decision"]["stages"]
    decision["older"] = decision.pop("alternate")
    stages = aggregate["flash"]["stages"]
    stages["short-reason"] = stages.pop("clause-review")
    text, chart = report.render(aggregate)
    assert "| 3 | 0.0000100 | 100.0% | 0.0262144 |" in text
    assert "| 2 | 0.00008130 | 100.0% | 0.00000000 |" in text
    assert text.count("`older`") == text.count("`short-reason`") == 1
    assert chart.count("Older reviews") == chart.count("Review drafts") == 1


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda d: d.update(ready=False), "final expenses"),
        (lambda d: d.update(schema="unknown"), "final expenses"),
        (lambda d: d["flash"].update(distinct_requests=4), "Distinct"),
        (lambda d: d["flash"]["stages"].pop("literal-claim"), "reconcile"),
        (lambda d: d["decision"]["stages"].pop("alternate"), "reconcile"),
        (lambda d: d["flash"]["total"].update(status={"pending": 3}), "status"),
        (lambda d: d["flash"]["total"].update(estimated_cny=-1), "amount"),
        (lambda d: d["flash"]["total"].update(cached_tokens=11), "usage"),
        (lambda d: d["flash"]["total"]["by_tariff"].update(peak=flash()), "tariff"),
        (lambda d: d["decision"]["total"].update(reserved_usd="NaN"), "amount"),
        (lambda d: d["decision"]["stages"].update({"<script>": {}}), "stage"),
    ],
)
def test_inconsistent_aggregate_cannot_enter_reports(aggregate, change, message):
    change(aggregate)
    with pytest.raises(ValueError, match=message):
        report.render(aggregate)


def test_prepare_has_a_nested_allowlist_then_checks_use_only_public_data(
    aggregate, tmp_path, monkeypatch
):
    monkeypatch.setattr(expenses, "OUTPUT", tmp_path / "full.json")
    monkeypatch.setattr(expenses, "build", lambda: pytest.fail("Unexpected ledger access"))
    for key, path in [("PUBLIC", "usage.json"), ("REPORT", "report.md"), ("CHART", "chart.svg")]:
        monkeypatch.setattr(report, key, tmp_path / path)
    aggregate["flash"]["stages"]["literal-claim"]["by_tariff"]["peak"]["token_costs"]["extra"] = (
        "PRIVATE"
    )
    aggregate["decision"]["total"]["project"] = "PRIVATE"
    expenses.OUTPUT.write_text(json.dumps(dict(aggregate, ready=False)))
    with pytest.raises(ValueError, match="final expenses"):
        report.main(["--prepare"])
    assert not report.PUBLIC.exists()
    expenses.OUTPUT.write_text(json.dumps(aggregate))
    report.main(["--prepare"])
    assert not report.REPORT.exists() and not report.CHART.exists()
    assert "PRIVATE" not in report.PUBLIC.read_text()
    assert "cache_savings_cny" not in report.PUBLIC.read_text()
    expenses.OUTPUT.unlink()
    report.main(["--write"])
    report.main(["--check"])
    for path in (report.REPORT, report.CHART):
        original = path.read_bytes()
        path.write_bytes(original + b"\n")
        with pytest.raises(ValueError, match="Stale"):
            report.main(["--check"])
        path.write_bytes(original)
    report.PUBLIC.write_text(json.dumps(aggregate))
    with pytest.raises(ValueError, match="Unexpected fields"):
        report.main(["--check"])
    with pytest.raises(SystemExit):
        report.main(["--prepare", "--write"])
