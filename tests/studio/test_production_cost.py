"""The comparison changes routing, never the inputs, labels or prices seen by another branch."""

import copy

import pytest

from research.data_recovery import production_report as prices


def row(**changes):
    return dict(
        dict(
            id="1",
            group="selected",
            route="prioritize",
            screen=200,
            index=900,
            writer=101,
            first=202,
            second=303,
            scope=404,
            index_pass=1,
            candidate=1,
            core=1,
            all=1,
        ),
        **changes,
    )


def test_screening_is_charged_everywhere_second_decision_only_after_first_review():
    records = [
        row(),
        row(route="retain", index_pass=0),
        row(index=0, index_pass=0, candidate=0, scope=0, second=0),
    ]
    baseline = copy.deepcopy(records)
    summary = prices.summarize(records)
    assert records == baseline
    assert summary["screen"]["google_usd"]["total"] == pytest.approx(600 / prices.UNITS)
    assert summary["both"]["google_usd"]["total"] == pytest.approx(1500 / prices.UNITS)
    assert summary["index"]["google_usd"]["total"] == pytest.approx(1800 / prices.UNITS)
    assert summary["flash"]["google_usd"]["total"] == 0
    assert summary["both"]["flash_cny_off_peak"]["total"] == pytest.approx(1313 / prices.SCALE)
    assert summary["flash"]["counts"]["endorsed"] == 2
    assert summary["both"]["counts"]["endorsed"] == 1


def test_failed_check_still_costs_money_and_prevents_advancement():
    records = [row(index_pass=0)]
    trial = prices.arm(records, screen=True, index=True)
    assert trial["cny_per_endorsement"] == dict(off_peak=None, peak=None)
    assert trial["google_usd"]["total"] > 0
    assert trial["flash_cny_off_peak"]["total"] == pytest.approx(303 / prices.SCALE)


@pytest.mark.parametrize(
    "invalid",
    [
        {"candidate": 2},
        {"scope": 0},
        {"index": 0},
        {"second": 0},
        {"writer": 0},
        {"group": "outside"},
        {"route": "defer"},
        {"screen": 202},
        {"first": -5},
    ],
)
def test_invalid_rows_do_not_shift_costs(invalid):
    ref = dict(id="1", group="selected", tokens=200, useful=0.65)
    prices.consistency(row(), ref)
    with pytest.raises(ValueError):
        prices.consistency(row(**invalid), ref)


def test_new_method_reproduces_four_arms_by_pool_and_all_reader_grades():
    report = prices.report()
    for name, expected in (("flash", 64), ("screen", 63), ("index", 34), ("both", 33)):
        assert report["all"][name]["counts"]["endorsed"] == expected
        assert sum(p[name]["counts"]["endorsed"] for p in report["by_pool"].values()) == expected
    assert report["all"]["flash"]["counts"]["written"] == 1080
    assert report["all"]["screen"]["counts"]["written"] == 605
    for rate in ("off_peak", "peak"):
        costs = [report["all"][k]["cny_per_endorsement"][rate] for k in ("screen", "flash", "both")]
        assert costs[0] < costs[1] < costs[2]
