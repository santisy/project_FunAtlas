"""Historical review accounting from public counts and verdicts only."""

import json
import re
from xml.etree import ElementTree

import pytest

from scripts.studio.field import review_loss as loss


@pytest.fixture(scope="module")
def replay():
    return loss.collect()


def test_checked_artifacts_and_public_links(replay):
    rows, result = replay
    for suffix, content in loss.artifacts(rows, result).items():
        assert (loss.DEST / f"review-loss.{suffix}").read_bytes() == content.encode()
        assert str(loss.ROOT) not in content
        assert not re.search(r"\b[0-9a-f]{64}\b", content)
    for ref in re.findall(r"\]\(([^)]+)\)", loss.markdown(*replay)):
        assert (loss.DEST / ref.split("#")[0]).is_file()
    assert len(rows) == len({row["app"] for row in rows}) == 7300
    for dim in ("by_plan", "by_genre"):
        children = result[dim].values()
        assert sum(r["games"] for r in children) == len(rows)
        for k, total in result["all"]["counts"].items():
            assert total == sum(r["counts"][k] for r in children)


def test_three_draws_and_earlier_documents_are_disjoint(replay):
    rows, result = replay
    counts = result["all"]["counts"]
    assert (counts["received"], counts["invalid"], counts["overlap"]) == (597497, 984, 50835)
    assert (counts["captured"], counts["no_window"], counts["window"]) == (545678, 145422, 400168)
    assert counts["outside_study"] == 294482
    assert (counts["supplement_draws"], counts["supplement_kept"]) == (50145, 4806)
    assert counts["sampled"] == 105686 + 2880 + 4585 == 113151
    assert counts["unsampled"] == 432527
    assert counts["retained"] == 88 + 13023 + 299 + 438 == 13848
    assert (counts["first_checked"], counts["second_checked"]) == (625, 943)
    assert (counts["first_proposed"], counts["second_proposed"]) == (421, 640)
    for r in rows:
        assert r["received"] == r["invalid"] + r["overlap"] + r["captured"]
        assert r["captured"] == r["earlier"] + r["no_window"] + r["window"]
        assert r["window"] == r["outside_study"] + r["study_sampled"]
        assert r["captured"] == r["unsampled"] + r["sampled"]
        assert r["sampled"] == r["study_sampled"] + r["first_draws"] + r["second_draws"]
        assert (
            r["retained"]
            == r["earlier"] + r["study_published"] + r["first_kept"] + r["second_kept"]
        )
        assert r["earlier"] <= r["unsampled"]
        assert r["outcome_published"] == r["study_published"]
        assert r["study_sampled"] == sum(n for k, n in r.items() if k.startswith("outcome_"))
        for name in loss.UPDATES:
            assert (
                r[name + "_kept"]
                <= r[name + "_proposed"]
                <= r[name + "_checked"]
                <= r[name + "_draws"]
            )


def test_cumulative_flow_and_final_decisions_use_different_denominators(replay):
    _, report = replay
    c, reasons = report["all"]["counts"], report["reasons"]
    assert [c[f"study_{s}"] for s in loss.STEPS] == [
        105686,
        69912,
        66504,
        43668,
        26799,
        26387,
        19185,
        13071,
        13023,
    ]
    assert [n for _, n, _ in loss.breakdown(c)] == [
        35774,
        3408,
        22829,
        17195,
        7156,
        6114,
        187,
        13023,
    ]
    held = reasons["held_by_check"]
    assert held == {"eligible_fields": 26, "no_fields": 13, "no_support": 7}
    assert c["study_aligned"] - c["study_supported"] == c["outcome_challenged"] + held["no_support"]
    assert (
        c["study_supported"] - c["study_fields"] - held["no_fields"] + c["unresolved_opposed"]
        == 17195
    )
    assert c["unresolved_topic"] == 14057 and c["unresolved_opposed"] == 339
    assert (
        sum(v for k, v in c.items() if k.startswith("unresolved_"))
        == c["outcome_unresolved_fields"]
    )
    for outcome in ("filtered", "unconfirmed", "challenged", "admission", "precision"):
        assert sum(reasons[outcome].values()) == c["outcome_" + outcome]
    assert reasons["challenged"]["unsupported"] == 2310
    assert reasons["filtered"]["skipped"] == 24070


def test_reason_precedence_only_for_unresolved_rows():
    assert loss.field_reason("topic", None) == "topic"
    assert loss.field_reason("invalid", None) == "index-invalid"
    assert loss.field_reason("agree", "invalid") == "fields-invalid"
    assert loss.field_reason("stance", "no-lever") == "no-lever"
    assert loss.field_reason("stance", "no-appraisal") == "opposed"
    for index, fields in (
        ("topic", "ok"),
        ("stance", None),
        ("agree", "ok"),
        ("agree", "no-appraisal"),
    ):
        with pytest.raises(ValueError, match="Unexplained"):
            loss.field_reason(index, fields)


def test_quotas_zeroes_and_example(replay):
    rows, result = replay
    all_games = result["all"]
    assert all_games["per_game"]["retained"] == dict(
        p25=0,
        median=1,
        p75=2,
        p90=4,
        p95=9,
        maximum=63,
        zero=3218,
        ten_plus=338,
    )
    assert all_games["zero_retained"] == dict(no_text=236, no_window=71, no_draw=130, no_note=2781)
    assert all_games["games_with_updates"] == 133
    assert result["by_plan"]["light"]["games_at_cap"] == 4041
    assert result["by_plan"]["light"]["per_game"]["sampled"]["maximum"] == 6
    assert result["by_plan"]["depth"]["per_game"]["study_sampled"]["maximum"] == 32
    assert result["by_plan"]["depth"]["per_game"]["retained"]["median"] == 5
    game = next(r for r in rows if r["app"] == 265890)
    assert (game["captured"], game["window"], game["study_sampled"], game["retained"]) == (
        200,
        133,
        6,
        1,
    )
    assert (game["unresolved_topic"], game["unresolved_skip"], game["unresolved_no_cue"]) == (
        3,
        1,
        1,
    )
    depth = next(
        r for r in loss.table(loss.DEST.parent / "passage-depth.tsv") if r["app"] == "265890"
    )
    with pytest.raises(ValueError, match="Coverage mismatch"):
        loss.check_game(game, dict(depth, legacy_sampled_docs="1"))
    with pytest.raises(ValueError, match="Unreconciled"):
        loss.check_game(dict(game, outcome_filtered=1), depth)


def test_separate_cost_scopes(replay):
    _, report = replay
    costs = report["estimates_cny"]
    stages = costs["field_all_sources_by_stage"]
    baseline = json.loads((loss.EVAL / "field/audit.json").read_bytes())["pipeline_receipts"]
    assert sum(r["estimated_cny"] for r in stages.values()) == pytest.approx(
        baseline["estimated_cny"]
    )
    assert sum(r["requests"] for r in stages.values()) == 162060
    updates = costs["review_updates"]
    assert sum(r["requests"] for r in updates.values()) == 8296
    assert round(sum(r["estimated_cny"] for r in updates.values()), 2) == 22.18


def test_svg_is_accessible_and_proportional(replay):
    _, report = replay
    svg = ElementTree.fromstring(loss.figure(report))
    assert svg.get("role") == "img"
    assert "545,678" in svg.find(f"./*[@id='{svg.get('aria-labelledby')}']").text
    desc = svg.find(f"./*[@id='{svg.get('aria-describedby')}']").text
    assert all(k in desc for k in ("432,527", "105,686", "17,195", "7,465", "13,848"))
    bars = []
    for item in svg.iter():
        kind = item.tag.rsplit("}", 1)[-1]
        assert kind in {"svg", "rect", "path", "g", "text", "title", "desc"}
        assert float(item.get("x", 0)) + float(item.get("width", 0)) <= float(svg.get("width"))
        assert float(item.get("y", 0)) + float(item.get("height", 0)) <= float(svg.get("height"))
        if item.get("x") == "310":
            bars.append(float(item.get("width")))
    values = [n for _, n, _ in loss.breakdown(report["all"]["counts"])]
    assert bars == pytest.approx([384 * n / max(values) for n in values], abs=0.00051)
