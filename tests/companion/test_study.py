"""Validate the locked scoring rules with synthetic records, without reading any evaluation slots."""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import pytest

from funatlas.flash import MODEL, Completion, Usage, payload, request_digest
from funatlas.studio.billing import FINGERPRINT, charged, reserved
from research.companion import meter, protocol, score
from tests.companion.test_conversation import reply


def test_numeric_syntax_cannot_buy_credit_with_a_reference():
    for value in ["2.00", 2, 2.0]:
        a = protocol.numeric(reply({}, json.dumps(dict(value=value, confidence="high"))), "2")
        assert a["status"] == "correct" and a["valid_form"]
    for value in [True, "2 points", "R1", " 2.0 and 3 "]:
        assert protocol.numeric(reply({}, json.dumps({"value": value})), "2")["status"] == "invalid"
    assert (
        protocol.numeric(reply({}, '{"value":null,"confidence":"unknown"}'), "2")["status"]
        == "unknown"
    )
    assert protocol.numeric(reply({}, '{"value":3,"confidence":"high"}'), "2")[
        "high_confidence_error"
    ]
    assert protocol.numeric(reply({}, '{"value":"2"}', finish="length"), "2")["status"] == "invalid"


def test_masked_request_and_entire_document_withholding(search):
    source = next(k for k in search.k.by_app[2666510] if k in search.public)
    k = search.k
    q = protocol.Query(text=k.pack.notes[source].statement, scope=protocol.Scope(app=2666510))
    arms = protocol.views(search, q, k.pack.notes[source].digest)
    assert source not in arms["withheld"]["keys"]
    assert not any(
        k.pack.notes[key].digest == k.pack.notes[source].digest for key in arms["withheld"]["keys"]
    )
    case = dict(
        task=dict(
            id="fake",
            date="today",
            value="SECRET",
            key="HIDDEN",
            game="Fake",
            cue="Costs [amount] coins.",
        ),
        test="fact",
        arms=arms,
    )
    for arm in protocol.FACTS:
        raw = json.dumps(protocol.maker(case, arm))
        assert not any(s in raw for s in ["SECRET", "HIDDEN", "unaided", "companion", "withheld"])
    assert not arms["unaided"]["keys"]


def test_blinded_judge_excludes_conditions_and_votes_must_agree():
    pair = protocol.PAIRS[0]
    case = dict(
        test="design",
        task=dict(id="fake", batch="synthetic", text="Rule"),
        arms={a: {"keys": ["secret"], "rows": [{"game": "Title Test"}]} for a in pair},
    )
    answers = {a: reply({}) for a in pair}
    obj = json.loads(answers[pair[0]].content)
    obj["reason"] = "See Title Test R1"
    answers[pair[0]] = reply({}, json.dumps(obj))
    x = protocol.anonymous(answers, case)
    row = case["task"]
    a, b = [protocol.judge(row, x, pair, o) for o in [0, 1]]
    for body in (a, b):
        text = body["messages"][1]["content"]
        assert not any(s in text for s in ("Title Test", "R1", "used", "secret", *pair))
    assert (
        json.loads(a["messages"][1]["content"])["A"] == json.loads(b["messages"][1]["content"])["B"]
    )
    vote = reply({}, '{"better":"A","violates_a":false,"violates_b":true}')
    alt = reply({}, '{"better":"B","violates_a":true,"violates_b":false}')
    data = {"cases": [case]}

    def outcome(second):
        results = {("judge-0-0", "fake"): vote, ("judge-0-1", "fake"): second}
        return score.evaluate(data, results)[1][0]["pairs"]["-".join(pair)]

    assert outcome(vote)["result"] == "disagreement" and not outcome(vote)["net"]
    assert abs(outcome(alt)["net"]) == 1 and len(outcome(alt)["repeat_rule_flags"]) == 1
    assert outcome(None)["net"] == 0
    assert not protocol.ballot(
        row, pair, 0, reply({}, '{"better":"A","violates_a":0,"violates_b":false}')
    )


def test_intervals_are_paired_and_clustered_and_holm_is_monotone():
    equal = score.interval([(i // 5, v) for i in range(120) for v in (-1, 1)])
    assert equal["net"] == 0 and equal["ci95"] == [0, 0] and equal["group_sign"]["tied"] == 24
    grouped = score.interval([(i // 5, 1 if i < 10 else 0) for i in range(120)])
    assert grouped["group_sign"] == dict(positive=2, negative=0, tied=22, p=0.5)
    strong = score.interval([(i, 1) for i in range(120)])
    score.holm([equal, grouped, strong])
    assert strong["pass"] and not equal["pass"] and not grouped["pass"]
    assert strong["p_holm"] == 3 * strong["group_sign"]["p"]


def test_study_ceiling_is_shared_across_workers_and_counts_uncertain_calls(tmp_path, monkeypatch):
    body = payload("system", "example", limit=75)
    monkeypatch.setattr(meter, "CAP", reserved(body) * 2)
    monkeypatch.delenv("FUNATLAS_DAILY_CNY", raising=False)

    class Provider:
        def complete(self, body):
            raise RuntimeError("Unknown provider status")

    db = tmp_path / "bill.db"
    service = meter.Meter(Provider(), db)

    def attempt(_):
        with pytest.raises(RuntimeError) as exc:
            service.measure("probe", body)
        return str(exc.value)

    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(attempt, range(5)))
    assert results.count("Unknown provider status") == 2
    assert meter.usage(db)["maker19-probe"]["pending"] == 2


def test_charges_adjust_after_confirmed_receipt(tmp_path, monkeypatch):
    class Provider:
        def complete(self, body):
            return Completion(
                input_sha256=request_digest(body),
                requested_at=datetime.now(UTC),
                model=MODEL,
                fingerprint=FINGERPRINT,
                ms=17,
                finish="stop",
                usage=Usage(prompt_tokens=12, completion_tokens=11),
                content="{}",
            )

    db = tmp_path / "bill.db"
    monkeypatch.delenv("FUNATLAS_DAILY_CNY", raising=False)
    service = meter.Meter(Provider(), db)
    body = payload("system", "example", limit=75)
    paid = service.measure("probe", body)
    assert meter.usage(db)["maker19-probe"]["peak_units"] == charged(paid) < reserved(body)


def test_packed_records_reconstruct_the_exact_user_message(tmp_path):
    import gzip

    from research.companion.run import store_gzip

    row = dict(id="R1", game="P", date="today", role="player", text="A statement.")
    doc = dict(test="design", task={"text": "Why?"}, arms={"plain": {"rows": [row]}})
    path = tmp_path / "study.json.gz"
    store_gzip(path, doc)
    with gzip.open(path, "rt") as stream:
        copy = json.load(stream)
    assert protocol.maker(doc, "plain") == protocol.maker(copy, "plain")


def test_player_questions_hide_the_expected_reaction_and_grade_once_per_exact_answer():
    from research.companion import conditional as c

    task = dict(
        id="xyz",
        game="game",
        mechanic="jump",
        app=2,
        genre="arcade",
        eligible=7,
        condition="on a bridge",
        source="The bridge is slippery",
        expected="HIDDEN",
        key="PRIVATE",
    )
    item = dict(task=task, arms={k: dict(rows=[], keys=[]) for k in c.FACTS})
    data = dict(cases=[item])
    calls = list(c.writers(data))
    assert len(calls) == 4 and len({request_digest(body) for _, _, body in calls}) == 1
    assert "HIDDEN" not in json.dumps(calls) and "PRIVATE" not in json.dumps(calls)
    answers = {(stage, i): reply(body, '{"outcome":" Slipped "}') for stage, i, body in calls}
    answers["player-unaided", "xyz"] = reply({}, '{"outcome":null}')
    answers["player-withheld", "xyz"] = reply({}, '{"outcome":true}')
    grades = list(c.graders(data, answers))
    assert (
        len(grades) == 2 and "HIDDEN" in json.dumps(grades) and "PRIVATE" not in json.dumps(grades)
    )
    for stage, i, body in grades:
        answers[stage, i] = reply(body, '{"match":true}')
    result = c.evaluate(item, answers)["arms"]
    assert result["plain"] == result["companion"] and result["plain"]["match"]
    assert not result["unaided"]["match"] and not result["withheld"]["match"]
    answers[grades[0][:2]] = reply({}, '{"match":false}')
    assert c.evaluate(item, answers)["arms"]["plain"]["disagreement"]
    answers[grades[0][:2]] = reply({}, '{"match":1}')
    assert c.evaluate(item, answers)["arms"]["plain"]["invalid_grade"]
