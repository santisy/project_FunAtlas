"""The evaluation must fail on label exposure, swapped sources, new criteria and overwritten answers."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import UTC, datetime

import pytest

from research.maker_workflows.architecture import accounting as money
from research.maker_workflows.architecture import outcomes as results
from research.maker_workflows.architecture import packet_reader as isolation
from research.maker_workflows.architecture import requests, roles, trial
from research.maker_workflows.architecture.common import save


def test_reject_extra_fields(tmp_path):
    path = tmp_path / "inputs.json"
    save(
        path,
        {"topic": {"genre": "puzzle", "query": "What happened here?", "criterion": "keep out"}},
    )
    with pytest.raises(ValueError, match="Unexpected"):
        trial.cases(tmp_path)
    with pytest.raises(ValueError, match="frozen"):
        save(path, {"q": {}})


def test_scope_leaks_and_writer_reuse():
    t = {"x": dict(kind="design", genre="idle", question="What price?", extra="secret")}
    n = {
        "a": dict(document="a", genre="idle", statement="The first observation."),
        "b": dict(document="b", genre="idle", statement="The second observation."),
    }
    r = {"x": {"first": ["a", "b"], "arms": {m: dict(keys=["b", "a"]) for m in "ABCD"}}}
    data = roles.panels("exam", t, r, n)
    assert len(data["x"]) == 2
    shown = next(v for v in data["x"].values() if len(v["arms"]) > 1)
    assert "secret" not in str(shown["public"])
    assert set(shown["public"]) == {"genre", "question", "reports"}
    assert set(shown["mappings"]) == set("HABCD")
    r["x"]["first"] = ["a", "a"]
    with pytest.raises(ValueError, match="Bad panel"):
        roles.panels("exam", t, r, n)
    r["x"]["first"] = ["a", "b"]
    n["a"]["genre"] = "arcade"
    with pytest.raises(ValueError, match="Wrong genre"):
        roles.panels("exam", t, r, n)


def test_assessor_and_unequal_options():
    t = {"z": dict(kind="revision", genre="puzzle", question="What can change?")}
    r = {
        "z": {
            "U": dict(text="Same", basis="private no-tool rationale"),
            "H": dict(text="Same", basis="other"),
            "A": dict(text="Other", basis="hidden"),
        }
    }
    values = next(iter(roles.rank("salt", "reader", t, r)["z"].values()))
    assert len(values["groups"]) == 2 and set(values["public"]["options"].values()) == {
        "Same",
        "Other",
    }
    assert all(x not in str(values["public"]) for x in ("private", "hidden"))


def test_judgment_bounds():
    panel = dict(
        format=roles.RANK_FIELDS, items=[{"id": "a", "options": {"A": "item", "B": "other"}}]
    )
    valid = "a|12|11|10|One version measures both the useful effect and its cost."
    assert isolation.validate(panel, valid)["a"]["legal"] == "11"
    for s in [
        valid.replace("12", "13"),
        valid.replace("12", "123"),
        valid.replace("a|", "b|"),
        valid + "\n" + valid,
    ]:
        with pytest.raises(ValueError):
            isolation.validate(panel, s)


def test_only_available_citations():
    panel = dict(format=roles.AUTHOR_FIELDS, items=[dict(id="q", reports={"c": "Source"})])
    valid = "q|That was their reported choice.|c|The account mentions this outcome."
    assert isolation.validate(panel, valid)["q"]["citations"] == "c"
    for s in [
        valid.replace("|c|", "|a|"),
        valid.replace("|c|", "|c,c|"),
        valid.replace("|c|", "|-|"),
        "",
    ]:
        with pytest.raises(ValueError):
            isolation.validate(panel, s)


def test_paired_scores_and_multiple_testing():
    assert results.sign(6, 4) == 0.75390625
    assert results.sign(0, 0) == 1 and results.sign(0, 7) == 2 / (2**7)
    assert results.holm({"c": 0.055, "a": 0.005, "b": 0.06}) == {"a": 0.015, "b": 0.11, "c": 0.11}
    assert results.compare_practical([2, 3], [1, 1]) == 1
    assert results.compare_practical([1, 4], [1, 3]) == 0
    assert results.compare_practical([2, 1], [1, 2]) == 0
    assert results.compare_practical([2, 2], [4, 5]) == -1
    assert results.power()[2]["power"] == 0.8433
    assert results.bootstrap({0: [1, 1], 1: [1]}) == [1, 1]


def test_sufficient_witness_for_diagnosis():
    q = {"q": {"kind": "personal", "family": "natural", "question": "What did one player do?"}}
    answers = {"q": {a: {"refs": ({"a": "z"} if a in "AD" else {})} for a in "HABCD"}}
    metrics = {"q": {a: {"complete": False} for a in "HABCD"}}
    windows = {
        "q": {
            a: dict(shown=(["z"] if a in "ABD" else []), considered=(["z"] if a in "ABCD" else []))
            for a in "HABCD"
        }
    }
    assert set(results.attribution(q, metrics, windows, answers, {})["q"].values()) == {
        "undetermined"
    }
    metrics["q"]["A"]["complete"] = True
    assert results.attribution(q, metrics, windows, answers, {}) == {
        "q": dict(
            A="success",
            B="available_to_writer",
            C="lost_at_selection",
            D="same_citations_incomplete",
            H="absent_from_candidate_window",
        )
    }


def test_masked_writers_not_repeated(monkeypatch):
    packets = {}

    def fake(key, items, brief, fields):
        packets[key] = items
        return key

    monkeypatch.setattr(roles, "issue", fake)
    data = {q: {a: dict(public=dict(query=q)) for a in range(1 + q % 6)} for q in range(144)}
    t = roles.deal("salt", "writer", data, 21, "prompt", [])
    assert sum(map(len, t.values())) == sum(map(len, data.values()))
    assert all(len({x["query"] for x in pack}) == len(pack) <= 21 for pack in packets.values())


def test_blind_authors_have_no_sources():
    for family in ("natural", "adversarial"):
        jobs, meta = requests.assignment("seed", family)
        assert len(meta) == (600 if family == "natural" else 60)
        assert all("sources" not in row for job in jobs.values() for row in job["items"])


def test_budget_pending_and_failed_request(monkeypatch, tmp_path):
    monkeypatch.delenv("FUNATLAS_DAILY_CNY", raising=False)

    class Failing:
        def complete(self, body):
            raise RuntimeError("Uncertain")

    path = tmp_path / "meter.db"
    meter = money.Meter(Failing(), path)
    with pytest.raises(ValueError, match="Unknown"):
        meter.measure("arbitrary", {})
    body = trial.prompt.initial(trial.Question(genre="idle", query="One game?"))
    with pytest.raises(RuntimeError, match="Uncertain"):
        meter.measure("plan-turn", body)
    assert sum(r["pending"] for r in money.usage(path).values()) == 1
    with closing(sqlite3.connect(path)) as db:
        estimate = money.CAP - money.total(db) + 1
        with pytest.raises(RuntimeError, match="Daily"):
            meter.check_reservation(db, datetime.now(UTC), estimate)
        # Reopening a meter after the failed reservation can never top up the study.
        after_restart = money.Meter(Failing(), path)
        with pytest.raises(ValueError, match="cap"):
            after_restart.check_reservation(db, datetime.now(UTC), estimate)
        monkeypatch.setenv("FUNATLAS_DAILY_CNY", "0")
        disabled = money.Meter(Failing(), path)
        with pytest.raises(RuntimeError, match="Daily"):
            disabled.check_reservation(db, datetime.now(UTC), 1)


def test_clean_reader_refuses_embedded_labels():
    row = dict(id="a", question="What did the first player feel versus the second?")
    spec = [requests.field(k) for k in ("mode", "first", "second", "phrase", "alternate")]
    valid = "a|contrast|first player|the second|a short search|another search"
    assert isolation.validate(dict(items=[row], format=spec), valid)["a"]["mode"] == "contrast"
    with pytest.raises(ValueError, match="verbatim"):
        isolation.validate(
            dict(items=[row], format=spec), valid.replace("first player", "injected response")
        )


def test_development_questions_detected_without_reading_answers():
    from research.maker_workflows.architecture.overlap import hashes, matches

    text = "How did a player decide when to buy another engine before a race?"
    old = dict([hashes(text)])
    identical = text.upper().replace("?", "!")
    tasks = {
        str(i): dict(question=s, answer=text)
        for i, s in enumerate(
            (text, identical, text + " With what effect?", "What did she do?", "")
        )
    }
    out = matches(tasks, old)
    assert "4" not in out
    assert out["0"]["dev"]["exact"] == list(old)
    assert out["0"]["new"]["exact"] == ["1"]
    assert out["2"]["dev"]["near"] == list(old)
    assert out["2"]["dev"]["exact"] == []
    assert out["3"]["dev"]["near"] == []


def test_plan_does_not_let_a_duplicated_witness_pass():
    fields = [requests.field(k) for k in ("one", "two", "question")]
    items = [
        dict(id=q, sources={"A10": "We played to win.", "A11": "It stopped working."}) for q in "ab"
    ]
    spec = dict(format=fields, items=items)
    row = "a|A10|A11|How did the first team compare with the other?"
    with pytest.raises(ValueError, match="repeated source"):
        isolation.validate(spec, row + "\n" + row.replace("a|", "b|"))
    with pytest.raises(ValueError, match="four-word"):
        isolation.validate(spec, row + " We played to win.")
    assert isolation.validate(spec, row + "\nb|-|-|-")["b"]["question"] == "-"


def test_unaided_packet_has_no_other_reports_or_tasks():
    tasks = {"a": {"kind": "personal"}, "b": {"kind": "design"}, "c": {"kind": "revision"}}
    yes = {"public": {"reports": {"a": "A report."}}}
    no = {"public": {"reports": {}}}
    items = {"a": {"1": yes}, "b": {"1": yes, "2": no}, "c": {"1": yes, "2": no}}
    groups = roles.writing_groups(tasks, items)
    assert set(groups) == {"answer-read", "maker-read", "maker-unaided"}
    assert groups["maker-unaided"] == {"b": {"2": no}, "c": {"2": no}}
    assert set(groups["maker-read"]) == set(groups["maker-unaided"])


def test_missing_citations_override_positive_grade():
    one = dict(error="0", support="C")
    split = dict(error="0", support="P")
    marks = {a: one for a in "HABCD"}
    first = {"q": marks}
    second = {"q": dict(marks, C=split)}
    tasks = {"q": {"family": "natural", "kind": "contrast", "question": "Show two cases."}}
    answers = {"q": {k: {"refs": {"a": "x", "b": "y"}} for k in marks}}
    answers["q"]["A"]["refs"] = {}
    answers["q"]["B"]["refs"] = {"a": "x"}
    values = results.metrics(tasks, answers, [first, second], [], {}, {})["q"]
    assert all(not values[a]["complete"] for a in "ABC")
    assert not values["A"]["useful"]
    assert values["B"]["useful"] and values["C"]["useful"]
    assert values["D"]["complete"]
    tasks["q"]["family"] = "adversarial"
    assert results.metrics(tasks, answers, [first, second], [], {}, {})["q"]["A"]["complete"]
