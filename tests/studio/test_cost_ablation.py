"""A routed case pays for that screen even if later work never runs."""

import csv
import io
import json

import pytest

from research.data_recovery import cost_ablation as costs
from research.data_recovery import cost_quality as quality


def example(**edits):
    return dict(
        dict(
            id="x",
            screen=30,
            index=75,
            writer=100,
            final=200,
            writer_peak=1,
            final_peak=0,
            flash_pass=1,
            index_pass=1,
            route="prioritize",
            useful=0.8,
            reference="useful",
        ),
        **edits,
    )


def test_first_only_vs_index_only_and_together():
    rows = [example(), example(id="y", index_pass=0), example(id="z", route="retain", useful=0.21)]
    arms = costs.summary(rows, {"x": True, "y": False, "z": True})
    for key, gs, gi, w, d, n in (
        ("all", 0, 0, 3, 3, 3),
        ("all-index", 0, 225, 3, 2, 2),
        ("priority", 90, 0, 2, 2, 2),
        ("priority-index", 90, 150, 2, 1, 1),
    ):
        trial = arms[key]
        assert trial["google_usd"] == dict(screen=gs / 1e7, index=gi / 1e7, total=(gs + gi) / 1e7)
        assert trial["counts"]["candidates"] == n
        bill = w * 100 + d * 200
        assert trial["flash_cny"] == dict(
            off_peak=bill / 1e8, actual=(bill + 100 * w) / 1e8, peak=2 * bill / 1e8
        )
    assert arms["priority"]["counts"]["endorsed"] == 1
    assert arms["all"]["combined_cny_scenario"]["off_peak"] == 0.000009
    assert arms["all"]["reduction_percent"]["peak"] == 0


def test_reversible_deferral_preserves_audit_charges():
    rows = [
        example(id=k, route=k, useful=0.02, final=0, flash_pass=0, index_pass=0, index=0)
        for k in ("audit", "defer")
    ]
    paid = costs.costs(rows, "keep", True)
    assert paid["google_usd"]["screen"] == 60 / 1e7 and paid["counts"] == {"written": 1}
    assert paid["cny_per_candidate_off_peak"] is None
    assert (
        costs.costs(rows, "high", True)["combined_cny_scenario"]["off_peak"] == costs.FX * 60 / 1e7
    )


def test_private_reason_text_is_not_in_the_public_grade_format():
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter="\t")
    writer.writerow(quality.HEAD)
    writer.writerow(["a", 1, 1, 0, 1, 1, 1])
    raw = buf.getvalue().encode()
    result = quality.parse(raw, ["a"])
    assert quality.endorsed(result) == {"a": False}
    assert quality.endorsed(result, 3) == {"a": True}
    for text, ids in ((raw, ["b"]), (raw.replace(b"0", b"2"), ["a"]), (raw + raw, ["a", "a"])):
        with pytest.raises(ValueError):
            quality.parse(text, ids)


def test_rebuild_cost_scenarios_from_the_public_table():
    rows = list(costs.inputs())
    assert len(rows) == 1080
    check = json.loads(costs.REPORT.read_bytes())
    assert costs.summary(rows) == check["all"]
    assert sum(r["screen"] for r in rows) == 205062
    assert sum(r["index"] for r in rows) == 363798
    assert check["all"]["all"]["counts"]["verified"] == 407
    assert check["all"]["priority-index"]["counts"]["candidates"] == 65


def test_masked_grades_bind_every_flash_candidate_and_reproduce_public_report():
    report = quality.report()
    assert quality.OUTPUT.read_bytes() == quality.canonical(report) + b"\n"
    assert len(quality.RATINGS.read_bytes().splitlines()) == 238
    for group in ("all", "selected", "outside"):
        for key, row in report[group].items():
            votes = row["voted"]
            assert votes["all_three"]["both_yes"] <= votes["supported_and_useful"]["both_yes"]
            assert row["endorsed_lost"] >= 0
            if group == "all":
                for field in ("n", "both_yes"):
                    assert votes["all_three"][field] == sum(
                        report[sub][key]["voted"]["all_three"][field]
                        for sub in ("selected", "outside")
                    )
    arms = report["all"]
    assert arms["all"]["voted"]["all_three"]["both_yes"] == 154
    assert arms["priority"]["endorsed_lost"] == 3
    assert arms["priority-index"]["endorsed_lost"] == 101
    for rate in ("off_peak", "peak"):

        def unit(key, tariff=rate):
            return arms[key]["cost_per_endorsement"][tariff]

        assert unit("priority") < unit("all") < unit("priority-index")
