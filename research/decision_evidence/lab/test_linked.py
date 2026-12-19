"""Use the real snapshot to exercise admission boundaries and multi-document review."""

import json
from contextlib import closing

import pytest
from pydantic import ValidationError

from funatlas.studio.revision_types import ReviewState

from ..common import digest, read
from . import linked
from .library import Inspect, Released
from .linked import DATA, Connections, Explore, LinkedChange, validate
from .linked_acceptance import APP, BRIEF, proposal
from .session import Challenge, Session, SetBrief


@pytest.fixture(scope="module")
def library():
    with closing(Released()) as book:
        yield Connections(book)


def test_coverage_and_offsets(library):
    state = Session(library.book)
    current = {}
    offset = 0
    while offset is not None:
        page = library.find(
            state, Explore(question=None, genre="deckbuilder", offset=offset, limit=3)
        )
        for b in page.groups:
            assert b.rule.role == "rule" and b.rule.source.key not in current
            assert b.genre == "deckbuilder" and b.rule.attribution.startswith("Wikipedia")
            assert all(a.player.app == b.rule.app and a.player.role == "player" for a in b.accounts)
            current[b.rule.source.key] = len(b.accounts)
        offset = page.next_offset
    assert len(current) == page.matching_rules and sum(current.values()) == 66
    assert len(library.pairs) == 140
    assert len({p.rule for p in library.pairs}) == 80
    assert len({p.player for p in library.pairs}) == 135
    assert len({library.book.docs[p.rule]["app"] for p in library.pairs}) == 62
    assert not state.opened


@pytest.mark.parametrize(
    "options",
    [
        {},
        {"app": 0},
        {"limit": 9},
        {"offset": -1},
        {"app": True},
        {"question": "  "},
        {"genre": "unknown"},
        {"key": "../../../"},
        {"question": "text", "role": "player"},
    ],
)
def test_filters_fail_closed(options):
    with pytest.raises(ValidationError):
        Explore(**options)


def test_query_does_not_hide_a_disagreeing_report(library):
    state = Session(library.book)
    first = library.find(state, Explore(question="automatic sowing", limit=1))
    assert first.method == "bm25" and first.matching_rules >= 1
    (group,) = first.groups
    assert group.rule.app == APP and len(group.accounts) == 5
    assert group == library.find(state, Explore(app=APP)).groups[0]
    assert group == library.find(state, Explore(key=group.accounts[0].player.source.key)).groups[0]
    assert group == library.find(state, Explore(key=group.rule.source.key)).groups[0]
    assert not library.find(state, Explore(genre="puzzle", app=APP)).groups
    for q in ["the and for", '"NEAR(a b) * zzxyzxyzxyz', "⊙"]:
        result = library.find(state, Explore(question=q, app=APP))
        assert not result.groups and "unpaired" in result.guidance
    with pytest.raises(ValueError, match="Unknown app"):
        library.find(state, Explore(app=999999999999))
    assert not library.find(state, Explore(app=APP, offset=1000)).groups


def test_all_cards_and_visibility(library, monkeypatch):
    book = library.book
    state = Session(book)
    keys = {p.rule for p in library.pairs}
    receipts = set()
    for key in keys:
        (group,) = library.find(state, Explore(key=key)).groups
        assert group.rule.source.key == key and group.rule == book.card(key)
        for entry in group.accounts:
            p = library.index[entry.connection]
            assert p.rule == key and entry.player == book.card(p.player)
            assert entry.operation == p.operation
            receipts.add(p.receipt)
    assert receipts == set(library.index)
    monkeypatch.setattr(book, "reviews", lambda: ReviewState(excluded=list(keys)))
    assert not library.find(state, Explore(question="card")).groups
    assert not library.find(state, Explore(app=APP)).matching_rules


def test_a_changed_pair_or_source_is_never_silently_resolved(library, monkeypatch, tmp_path):
    book = library.book
    data = read(DATA)
    bad = data["links"][0]
    bad["player"] = data["links"][-1]["player"]
    with pytest.raises(ValueError, match="Unpinned"):
        validate(book, data)
    # Even if the container has been deliberately repinned, verify content and roles.
    monkeypatch.setattr(linked, "CONNECTIONS", digest(data))
    with pytest.raises(ValueError, match=r"Mismatched|Invalid link"):
        validate(book, data)
    data = read(DATA)
    data["cards"][bad["rule"]]["statement"] = "Imagined"
    monkeypatch.setattr(linked, "CONNECTIONS", digest(data))
    with pytest.raises(ValueError, match="Changed link"):
        validate(book, data)
    path = tmp_path / "mutated.json"
    path.write_text('{"edition":"changed",' + json.dumps(data)[1:])
    monkeypatch.setattr(linked, "DATA", path)
    with pytest.raises(ValueError):
        Connections(book)


@pytest.mark.parametrize("what", ["rule", "player"])
def test_validated_dependency_chain(library, monkeypatch, what):
    book = library.book
    s = Session(book)
    v = s.set_brief(SetBrief(brief=BRIEF)).revision
    rows = library.find(s, Explore(app=APP)).groups[0]
    rule = rows.rule.source
    players = rows.accounts[1:4]
    raw = proposal(v, rule.model_dump(), [p.model_dump() for p in players], True)
    change = LinkedChange.model_validate(raw)
    with pytest.raises(ValidationError):
        LinkedChange.model_validate(dict(raw, connections=raw["connections"][:1] * 2))
    with pytest.raises(ValueError, match="Open every"):
        library.assess(s, change)
    for src in [rule, *(a.player.source for a in players)]:
        s.open(Inspect(**src.model_dump()))
    with pytest.raises(ValueError, match="Unknown or withdrawn connection"):
        library.assess(s, LinkedChange.model_validate(dict(raw, connections=["e" * 64])))
    raw["submission"]["idea"]["analogies"].pop(0 if what == "rule" else 1)
    with pytest.raises(ValueError, match="both sources"):
        library.assess(s, LinkedChange.model_validate(raw))
    assert not s.reports
    good = library.assess(s, change)
    assert good.status == "within_sample" and good.distinct_documents == 4
    src = rule if what == "rule" else players[0].player.source
    monkeypatch.setattr(book, "reviews", lambda: ReviewState(excluded=[src.key]))
    assert not library.find(s, Explore(key=src.key)).groups
    assert s.review(good.name).status == "withheld"
    assert s.review(good.name).holds[0].code == "unavailable"
    monkeypatch.setattr(book, "reviews", None)
    s.challenge(Challenge(revision=v, source=src, objection="Different version"))
    assert not s.review(good.name).maker_hypothesis
    assert s.review(good.name).holds[0].code == "challenged"
    with pytest.raises(ValueError, match="withdrawn connection"):
        library.assess(s, change)
    fresh = Session(book)
    assert library.find(fresh, Explore(app=APP)).groups[0] == rows
    assert not s.review(good.name).maker_hypothesis
