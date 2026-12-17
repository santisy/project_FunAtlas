"""Separation and conservative scoring of cross-source evidence."""

from copy import deepcopy

import pytest

from research.maker_workflows.paired_search import panels, ratings


def fixture():
    data = dict(
        texts={"aa": "Adjust A", "pa": "Played A", "ab": "Adjust B", "pb": "Played B"},
        facts={"aa": dict(game=1, genre="puzzle"), "ab": dict(game=2, genre="puzzle")},
        groups={"aa": {"players": ["pa"]}, "ab": {"players": ["pb"]}},
    )
    tasks = {"q": dict(genre="puzzle", question="What is the change?")}
    cases = [["aa", "pa"], ["ab", "pb"]]
    ranks = {"q": dict(I=cases, J=cases[::-1], S=[], M=cases)}
    return tasks, ranks, data


def test_no_method_fields_or_duplicate_reading():
    tasks, ranks, data = fixture()
    result = panels.masked("test", tasks, ranks, data)
    assert len(result["q"]) == 2
    a, b = sorted(result["q"].values(), key=lambda t: len(t["arms"]))
    assert a["arms"] == ["S"] and not a["public"]["reports"]
    assert b["arms"] == ["I", "J", "M"]
    assert set(b["public"]) == {"genre", "question", "reports"}
    assert all(set(row) == {"player", "announcement"} for row in b["public"]["reports"].values())
    ranks["q"]["S"] = [["aa", "pb"]]
    with pytest.raises(ValueError, match="wrong game"):
        panels.masked("test", tasks, ranks, data)


def test_error_veto_and_required_citation():
    view = panels.masked("test", *fixture())
    a, b = sorted(view["q"], key=lambda h: len(view["q"][h]["arms"]))
    answers = {"q": {a: dict(citations="-"), b: dict(citations="a")}}
    ok = {"q": {k: dict(error="0", support="C") for k in (a, b)}}
    result, _ = ratings.resolve(view, answers, [ok, ok])
    assert not result["q"]["S"]["complete"] and not result["q"]["S"]["useful"]
    assert result["q"]["J"]["complete"]
    second = deepcopy(ok)
    second["q"][b] = dict(error="1", support="N")
    result, agreement = ratings.resolve(view, answers, [ok, second])
    assert not result["q"]["J"]["useful"] and result["q"]["M"]["flagged"]
    assert agreement["n"] == 2
    answers["q"][b]["citations"] = "d"
    with pytest.raises(ValueError):
        ratings.resolve(view, answers, [ok, ok])


def test_both_comparisons_and_external_audit_required():
    row = dict(n=300, wins=36, losses=6, adjusted_p=0.005, by_author=[0.005, 0.1])
    stats = {k: dict(complete=row.copy()) for k in ratings.PRIMARY}
    totals = {k: dict(flagged=9) for k in "IJM"}
    totals["M"]["flagged"] = 15
    assert ratings.qualifies(stats, totals, audit=True)
    assert not ratings.qualifies(stats, totals, audit=False)
    for k in stats:
        for edit in (dict(n=299), dict(wins=35), dict(adjusted_p=0.05), dict(by_author=[0, 0.15])):
            current = deepcopy(stats)
            current[k]["complete"].update(edit)
            assert not ratings.qualifies(current, totals, audit=True)
    totals["I"]["flagged"] = 8
    assert not ratings.qualifies(stats, totals, audit=True)
