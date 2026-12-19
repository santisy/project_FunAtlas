"""The optional selector exposes no files, hidden project state or generated bridge."""

import json
from types import SimpleNamespace

import pytest

from ..test_decisions import response
from .library import Card
from .reader import PublicQuestion, Reader, make, nomination, public
from .session import Session

TEXT = "Should I show a warning before the next delivery uses the last available boat?"
QUERY = PublicQuestion(public_question=TEXT)
DOCS = {
    "example": dict(
        allowed=True, role="player", text="One player wanted notice before spending the final move."
    )
}
CARD = Card(
    source=dict(key="example", receipt="a" * 64),
    role="player",
    channel="review",
    game="Game",
    app=123,
    date="2026",
    statement=DOCS["example"]["text"],
    scope=None,
    supplement=None,
    attribution=None,
)


def client():
    return Session(
        SimpleNamespace(
            docs=DOCS,
            search=lambda q, active: SimpleNamespace(
                method="bm25_e5", candidates=[CARD] if "example" in active else []
            ),
            available=lambda excluded: {"example"} - set(excluded),
            card=lambda k: CARD,
        )
    )


def test_session_memoization_and_disclosure():
    seen = []

    def fake(stage, body):
        assert stage == "decision-lab-reader"
        seen.append(json.loads(body["messages"][-1]["content"]))
        return response(
            body, json.dumps(dict(pick=1, bridge="This invented reason must not escape."))
        )

    reader = Reader(fake)
    s = client()
    s.excluded["private"] = "Some personal information"
    first = reader.review(s, QUERY)
    assert first.source == CARD and first.peak_cny_units > 0
    assert "invented" not in first.model_dump_json()
    assert not s.opened
    later = reader.review(s, QUERY)
    assert later.reuse and later.peak_cny_units == 0 and later.source == CARD
    s.excluded["example"] = "Wrong version"
    assert reader.review(s, QUERY).status == "no_candidates"
    assert seen == [{"project": TEXT, "items": [dict(id=1, role="player", text=CARD.statement)]}]


def test_no_resend_after_transport_failure():
    calls = []

    def fail(*_args):
        calls.append(1)
        raise RuntimeError("Hidden provider payload")

    reader, s = Reader(fail), client()
    for _ in range(2):
        with pytest.raises(ValueError, match="No automatic retry") as info:
            reader.review(s, QUERY)
        assert "payload" not in str(info.value)
    assert calls == [1]


@pytest.mark.parametrize(
    "statement",
    [
        "Input order matters. ~ Example and Example",
        "Thx to Example",
        "Ｔｈｘ to Example",
        "Input order matters. Reported by Example",
    ],
)
def test_source_credits_never_reach_optional_tool(statement):
    assert not public(TEXT + " ~ Example and Example")
    with pytest.raises(ValueError, match="credit"):
        make(
            {"x": {"allowed": True, "text": statement}},
            TEXT,
            ["x"],
        )


@pytest.mark.parametrize(
    "text",
    [
        "Email me at foo@example.invalid",
        "See https://example.com",
        "Bearer abc123",
        "API key is xyz",
        "x@r",
        "Passｗord xyz",
        "Another line\nx",
        "Ｐｈｏｎｅ number",
        "This was reported by Pat",
        "Put it in /tmp/data",
        "id 123456789012",
        "This belongs to @visitor.",
        "work " * 150,
        "sk-abcdefghijk",
        "secret token = example",
        "Call run(x) { return true }",
    ],
)
def test_public_filter(text):
    assert not public(text)


@pytest.mark.parametrize(
    "pick,status",
    [(0, "abstain"), (1, "selected"), (2, "invalid"), (True, "invalid"), (-1, "invalid")],
)
def test_only_valid_one_indexed_nominations(pick, status):
    body, order = make(DOCS, TEXT, ["example"])
    reply = response(body, json.dumps(dict(bridge="reason", pick=pick)))
    got, key = nomination(reply, body, order)
    assert got == status and key == ("example" if status == "selected" else None)
    with pytest.raises(ValueError):
        nomination(reply, dict(body, temperature=1), order)
    with pytest.raises(ValueError):
        nomination(reply.model_copy(update={"fingerprint": "abc"}), body, order)
    assert nomination(reply.model_copy(update={"finish": "length"}), body, order) == (
        "invalid",
        None,
    )


def test_filtered_or_repeated_candidate_rejected():
    with pytest.raises(ValueError):
        make(DOCS, TEXT, ["example", "example"])
    with pytest.raises(ValueError):
        make({"example": {"allowed": False}}, TEXT, ["example"])
