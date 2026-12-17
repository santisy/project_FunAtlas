import pytest

from funatlas.studio.account_terms import Language
from research.maker_workflows.effects.account_rank import Query, Statements


def query():
    return Query.parse(
        "How did instant retry after loss feel?",
        Language(
            interaction=["instant retry", "quick restart", "immediate respawn"],
            moment=["after death", "loss", "failed attempt"],
            response=["relief", "love"],
        ),
    )


def test_modifier_collision_cannot_create_a_phrase():
    idx = Statements(
        {
            "a": "One player enjoyed instant death and respawn animations.",
            "b": "One player found instant restart after failure encouraging.",
            "c": "One player dislikes instant death.",
        }
    )
    items = idx.rank(query())
    assert items[0].key == "b"
    assert items[0].cues[0] == ("instant", "restart")
    assert all(len(row.cues[0]) == 1 for row in items[1:])


def test_roles_do_not_share_tokens_or_players():
    terms = Language(interaction=["button"], moment=["button"], response=["annoying"])
    idx = Statements({"A": "button button", "B": "annoying"})
    q = Query.parse("real response", terms)
    assert [(m.key, m.cues) for m in idx.rank(q)] == [("A", (("button",), (), ()))]
    result = idx.rank(q, ["A", "B"])
    assert [m.key for m in result] == ["A", "B"]
    assert result[1].cues[0] == ()


def test_reranking_preserves_an_exact_window():
    idx = Statements({"a": "retry", "b": "loss", "c": "instant retry after a loss"})
    assert [m.key for m in idx.rank(query(), [])] == []
    assert {m.key for m in idx.rank(query(), ["b", "a"])} == {"a", "b"}
    for keys in (["a", "a"], ["z"]):
        with pytest.raises(ValueError, match="outside"):
            idx.rank(query(), keys)


def test_no_wish_promotion_and_fts_syntax():
    idx = Statements(
        {"1": "One player wanted a retry button.", "2": "One player used a retry button."}
    )
    terms = Language(interaction=['retry " OR * -'], moment=["the"], response=["player"])
    assert [m.key for m in idx.rank(Query.parse("retry?", terms))] == ["2", "1"]
    assert set(idx.reference(terms)) == {"1", "2"}
    assert Statements({}).rank(query()) == []
