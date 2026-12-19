"""Exercise precedent selection on invented records without accessing the held-out questions."""

import json

from research.companion import examples as e
from tests.companion.test_conversation import reply


def stub(**fields):
    return reply({}, json.dumps(fields))


def example():
    list_one = [
        dict(
            id="R1",
            game="Secret Game",
            role="player",
            date="2000",
            text="Picking a card locks the other lane.",
        )
    ]
    return dict(
        id="game-0-0",
        terms="card lane choice",
        text="Can a choice lock a lane?",
        batch="game-0",
        genre="arcade",
        memory=dict(game="Hidden Title", statement="Picking a card locks the other lane."),
        lists={k: dict(keys=["not-sent"], rows=list_one) for k in e.METHODS},
    )


def test_reader_and_both_raters_reuse_only_an_identical_candidate_in_one_brief():
    case = example()
    data = dict(edition="fake", rows=[case])
    [(stage, ident, body)] = e.readers(data)
    assert "not-sent" not in str(body)
    calls = {(stage, ident): stub(id="R1")}
    tasks = list(e.judges(data, calls))
    assert len(tasks) == 2
    for j, (stage, ident, body) in enumerate(tasks):
        user = json.loads(body["messages"][1]["content"])
        assert set(user) == {"question", "example"}
        assert user["example"] == case["memory"]["statement"]
        calls[stage, ident] = stub(fit="direct" if j == 1 else "adjacent")
    totals = e.result(data, calls)
    assert len(totals["totals"]) == 9
    assert all(v["disagree"] == 1 and not v["direct"] for v in totals["totals"].values())
    assert len(list(e.readers({"rows": [case, {**case, "id": "new"}]}))) == 2


def test_invalid_choices_and_terms_cannot_escape_the_list():
    assert not e.terms(stub(terms="one"))
    assert not e.terms(stub(terms="select 1 from candidates"))
    assert e.terms(stub(terms="commit lane block")) == "commit lane block"
    assert not e.memory(stub(game=None, statement=None))
    assert not e.memory(stub(game="Test", statement="Read at https://example.com."))
    assert e.grade(stub(fit="direct", extra=True)) == "invalid"
    case = example()
    [(stage, ident, _)] = e.readers(dict(rows=[case]))
    for choice, status in [(None, "declined"), ("R8", "invalid"), ("R1", "supplied")]:
        picked = e.selections(case, {(stage, ident): stub(id=choice)})
        assert picked[e.FOCUS][2] == status
