"""Checks for the retrospective, fixed-answer policy comparison."""

from collections import Counter
from copy import deepcopy

import pytest

from ..replay import load
from ..secondary import digest
from . import analyze


@pytest.fixture
def records():
    return load("decisions"), load("followup")["discovery"], load("decision-ballots")


def test_missing_never_agrees_and_same_game_is_weaker_than_identical_source():
    assert not any(analyze.keep(None, None, None, None, None, None).values())
    assert analyze.keep("one", 7, "player", "two", "three", 7) == {
        "selected": True,
        "first_equal": False,
        "rewrite_equal": False,
        "rewrite_game": True,
        "player": True,
    }
    assert analyze.keep("one", 7, "rule", "one", "one", 7) == {
        "selected": True,
        "first_equal": True,
        "rewrite_equal": True,
        "rewrite_game": True,
        "player": False,
    }


def test_routing_survives_replacement_of_all_posthoc_information(records):
    actions, routes, _ = records
    saved = analyze.prepare(*records)
    ballots = {}
    for q, item in actions.items():
        votes = ["identical"] if item["intact"] else []
        item["unaided"] = analyze.resolve(votes, "unaided", "selected")
        ballots[q] = {"unaided": votes}
        item["source_check"] = item["report_use"] = None
        item["direct"] = False
        for route in routes[q]["routes"].values():
            route["grade"] = "--"
    changed = analyze.prepare(actions, routes, ballots)
    assert all(changed[q]["method"] == previous["method"] for q, previous in saved.items())
    assert any(changed[q]["audit"] != previous["audit"] for q, previous in saved.items())
    assert analyze.assess(changed, "rewrite_equal")["unresolved"] == 216


def test_reproduce_agreement_from_receipts_with_constant_denominators(records):
    actions, discovery, _ = records
    report = analyze.compute(load)
    assert report == load("selection-check")
    for name, n, required in [("all", 216, 22), ("less", 104, 11)]:
        block = report[name]
        assert (block["n"], block["needed"]) == (n, required)
        keys = [
            q for q, row in actions.items() if name == "all" or (row["intact"] and row["unseen"])
        ]
        assert len(keys) == n
        by_key = {q: discovery[q]["routes"] for q in keys}
        keep = sorted(
            q
            for q, r in by_key.items()
            if r["review_literal"]["key"]
            and r["review_literal"]["key"] == r["review_planned"]["key"]
        )
        r = block["policies"]["rewrite_equal"]
        assert r["eligible"] == digest(keep)
        results = Counter(actions[q]["unaided"]["delta"] for q in keep)
        assert (r["wins"], r["losses"]) == (results[1], results[-1])
        assert r["direct"] == sum(actions[q]["direct"] for q in keep)
        assert r["net"] == (results[1] - results[-1]) / n
        assert r["flags"] == sum(actions[q]["unaided"]["issue"] for q in keep)
        base = block["policies"]["selected"]
        for entry in (*block["policies"].values(), *block["diagnostics"].values()):
            assert entry["wins"] + entry["losses"] + entry["unresolved"] == n
            assert entry["wins"] + entry["removed_wins"] == base["wins"]
            assert entry["losses"] + entry["removed_losses"] == base["losses"]
            assert entry["change"] == pytest.approx(entry["net"] - base["net"])
            assert entry["ceiling"] == entry["wins"] / n
            assert entry["coverage"] == entry["sources"] / n
            assert entry["precision"] == entry["direct"] / entry["sources"]
        assert block["diagnostics"]["direct"]["ceiling"] < 0.1
        assert all(x["net"] < 0.1 for x in block["policies"].values())


def test_no_missing_slots_reclassified_as_abstentions(records):
    prepared = analyze.prepare(*records)
    tally = Counter((x["intact"], x["method"]["selected"]) for x in prepared.values())
    assert tally == {(False, False): 6, (True, False): 65, (True, True): 145}
    assert sum(x["grade"]["outcome"] == "missing" for x in prepared.values()) == 7


@pytest.mark.parametrize(
    ("mutate", "why"),
    [
        ("drop", "Incomplete assignment"),
        ("panel", "Assignment drift"),
        ("same_source", "Conflicting record identity"),
        ("order", "Missing reversal"),
        ("missing", "Partial source"),
        ("score", "Changed decision vote"),
    ],
)
def test_alignment_and_individual_reversal_checks(records, mutate, why):
    actions, discovery, votes = records
    q = next(q for q, v in votes.items() if len(v["unaided"]) == 2 and all(v["unaided"]))
    row = discovery[q]["routes"]
    if mutate == "drop":
        del actions[q]
    elif mutate == "panel":
        actions[q]["unseen"] = not actions[q]["unseen"]
    elif mutate == "same_source":
        row["review_planned"] = deepcopy(row["review_literal"])
        row["review_planned"]["app"] += 1
    elif mutate == "order":
        votes[q]["unaided"][0]["order"] = votes[q]["unaided"][1]["order"]
    elif mutate == "missing":
        row["review_literal"]["key"] = None
    else:
        actions[q]["unaided"]["delta"] += 1
    with pytest.raises(ValueError, match=why):
        analyze.prepare(*records)
