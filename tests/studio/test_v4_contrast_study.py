"""Keep evidence choice, blind presentation and the two reading budgets separate."""

import json
from types import SimpleNamespace

import pytest

from scripts.studio.field import contrast_study as study
from scripts.studio.field.contrast_reviews import compare, followup


@pytest.fixture
def fixture():
    statements = {
        "a": "Rerolling a shop costs coins.",
        "b": "Rerolling a shop hurts.",
        "c": "I wanted to lock prices.",
        "d": "Maps let me plan.",
        "e": "A hidden fork confused me.",
        "f": "The timer is fast.",
        "g": "The timer is fast!",
    }
    pack = SimpleNamespace(
        notes={k: SimpleNamespace(statement=v) for k, v in statements.items()},
        apps=dict(zip("abcdefg", (1, 1, 1, 2, 2, 3, 3), strict=True)),
    )
    pools = {"a": ["b", "c"], "d": ["e"], "f": ["g"]}
    confirmed = [("a", "b"), ("d", "e")]
    return pack, pools, confirmed, [0.7, 0.8, 0.6, 0.99]


def test_second_readings_cannot_promote_or_remove_links(fixture):
    pack, _, _, _ = fixture
    pack.views = [SimpleNamespace(positive="a", negative="b")]
    choices = {("a", "b"): "trade-off", ("d", "e"): "misleading-label"}
    prior = {("a", "b"): "d002", ("f", "g"): "d001"}
    assert followup(choices, prior) == {("d", "e"): "x001"}
    readings = {
        ("a", "b"): dict(reason="unclear", id="d002"),
        ("d", "e"): dict(reason="trade-off", id="x001"),
    }
    report = compare(pack, choices, readings)
    assert report["counts"] == {"retain_hold": 1, "reject_pass": 1}
    assert [r["id"] for r in report["pairs"] if r["released"]] == ["d002"]
    with pytest.raises(ValueError, match="Incomplete"):
        compare(pack, choices, {})
    pack.views = []
    with pytest.raises(ValueError, match="Published"):
        compare(pack, choices, readings)


def test_double_budget_mask_and_paired_outcomes(fixture):
    pack, pools, _, _ = fixture
    selected = study.select(*fixture)
    matched, budget = selected["matched"], selected["budget"]
    assert set(matched["flash"]) == set(matched["words"]) == {("a", "b"), ("d", "e")}
    assert set(matched["vectors"]) == {("a", "c"), ("d", "e")}
    assert budget["vectors"] == [("f", "g"), ("a", "c")]
    assert budget["words"] == [("f", "g"), ("a", "b")]
    ids = study.mask(selected)
    assert len(ids) == 4
    rows = list(map(json.loads, study.presentation(pack.notes, ids).splitlines()))
    assert all(set(r) == {"id", "left", "right"} for r in rows)
    for pair, row in zip(ids, rows, strict=True):
        assert row["id"] == ids[pair]
        assert {row["left"], row["right"]} == {pack.notes[k].statement for k in pair}
    votes = {p: "trade-off" if p == ("a", "b") else "unclear" for p in ids}
    table = study.results(pack, pools, selected, ids, votes)
    assert table["matched"]["paired_decisions"]["flash_vectors"] == {"pass_hold": 1, "hold_hold": 1}
    assert table["budget"]["overlap"]["flash_words"] == {"games": 1, "pairs": 1}
    assert table["multiple"]["methods"]["flash"]["total"] == 1
    assert table["multiple"]["methods"]["vectors"]["passed"] == 0


def test_reject_misaligned_pairs_scores_and_judgments(fixture, tmp_path, monkeypatch):
    pack, pools, confirmed, scores = fixture
    with pytest.raises(ValueError, match="vector scores"):
        study.select(pack, pools, confirmed, [*scores[:-1], float("nan")])
    assert study.jaccard(set(), set()) == 0
    path = tmp_path / "matches.jsonl"
    row = dict(
        app=1,
        positive=["a"],
        negative=["b"],
        shortlist=[dict(positive="a", negative="e")],
        confirmed=1,
    )
    monkeypatch.setattr(study, "samples", lambda _: [(1, ["a"], ["b"])])
    path.write_text(json.dumps(row))
    with pytest.raises(ValueError, match="outside pool"):
        study.population(pack, path)
    row["shortlist"][0]["negative"] = "b"
    path.write_text(json.dumps(row))
    assert study.population(pack, path) == ({"a": ["b"]}, [("a", "b")])
    labels = tmp_path / "judgments.tsv"
    ids = {("a", "b"): "d001"}
    text = "id\treason\trationale\nd001\tunclear\tThe actual cost is ambiguous.\n"
    labels.write_text(text)
    assert study.judgments(labels, ids) == {("a", "b"): "unclear"}
    labels.write_text(text + text.splitlines()[-1])
    with pytest.raises(ValueError, match="masked"):
        study.judgments(labels, ids)


def test_no_second_title_or_editorial_choice(fixture):
    pack, pools, confirmed, scores = fixture
    pack.apps["d"] = pack.apps["e"] = pack.apps["a"]
    selected = study.select(pack, pools, confirmed, scores)
    assert all(len(group) == 1 for t in selected.values() for group in t.values())
    assert study.select(pack, pools, confirmed[::-1], scores) == selected
    with pytest.raises(ValueError, match="No confirmed"):
        study.select(pack, pools, [], scores)
