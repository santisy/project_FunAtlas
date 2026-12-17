"""Offline guardrails for the independent account search, reader and support verifier."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from dataclasses import replace

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import ValidationError

from funatlas.studio import account_reader as reader
from funatlas.studio import advisor
from funatlas.studio.design_evidence import Pool, Scope
from funatlas.studio.engine import RETRY, encode
from funatlas.studio.release import SnapshotLibrary
from funatlas.studio.retrieval import Matches, Ranking
from funatlas.studio.revision_types import ReviewNote, ReviewState
from funatlas.studio.statement_search import Statements, expression, weave
from tests.studio.test_v4_dialogue import Script

SCOPE = Scope(
    apps=[], channels=["review", "discussion"], genres=[], excluded_pins=[], unresolved=[]
)
STORY = "After checking the lantern preview, one player chose the longer path."
CHOICE = dict(
    id=0,
    fit="direct",
    action="checking the lantern preview",
    outcome="chose the longer path",
    connection="Which choice would you track in your own game?",
)
CONTEXT = dict(turn=1, intent="source", scope=SCOPE.model_dump(), pins=[], game="", playtest="")
EMPTY = ReviewState()


@pytest.fixture(scope="module")
def fixture(pack):
    keys = [k for k, n in pack.notes.items() if pack.sources[n.source].channel == "review"][:65]
    assert len(keys) > 20
    notes = pack.notes.copy()
    for i, k in enumerate(keys):
        statement = STORY if i == 0 else f"Player {i} saw a long lantern path."
        notes[k] = notes[k].model_copy(update=dict(statement=statement))
    genres = {app: "arcade" for app in set(pack.apps.values())}
    genres[pack.apps[keys[0]]] = "puzzle"
    corpus = replace(pack, notes=notes, genres=genres)
    return SnapshotLibrary(corpus, "7" * 64, None, None, grades={}), keys


@pytest.fixture
def studio(fixture, monkeypatch):
    monkeypatch.setattr(SnapshotLibrary, "read", lambda self: nullcontext())
    return fixture


def pool(keys, scope=SCOPE):
    return Pool(scope, ["lantern"], [Ranking(keys, [], Matches({}, {}, False), {})], [])


@given(st.lists(st.lists(st.sampled_from(list("abcdef")), max_size=12), max_size=7))
def test_union_preserves_first_encounter_per_round(lists):
    merged = weave(*lists)
    assert set(merged) == set().union(*lists)
    assert len(merged) == len(set(merged))
    positions = {
        item: min((lane.index(item), j) for j, lane in enumerate(lists) if item in lane)
        for item in merged
    }
    assert merged == sorted(merged, key=positions.get)


@given(st.lists(st.text(max_size=250), max_size=4))
@settings(max_examples=220, deadline=None)
def test_fts_input_always_inert(phrases):
    query = expression(phrases)
    assert expression(phrases * 2) == query
    if query:
        assert len(query.split(" OR ")) <= 80
        db = sqlite3.connect(":memory:")
        try:
            db.execute(
                "CREATE VIRTUAL TABLE notes USING fts5(sentence, tokenize='porter unicode61')"
            )
            db.execute("INSERT INTO notes VALUES('example data')")
            db.execute(
                "SELECT rowid FROM notes WHERE notes MATCH ? ORDER BY rank", (query,)
            ).fetchall()
        finally:
            db.close()


def test_porter_respects_visibility_before_cutoff(studio):
    lib, keys = studio
    idx = lib.statements
    assert idx is lib.statements
    assert idx.search(["checking lantern preview"], SCOPE, EMPTY, limit=1) == keys[:1]
    order = idx.search(["lantern"], SCOPE, EMPTY, limit=80)
    assert set(keys) <= set(order)
    assert idx.search(["lantern"], SCOPE, ReviewState(excluded=order[:20]), limit=2) == order[20:22]
    for fields in [
        dict(channels=[]),
        dict(channels=["wiki"]),
        dict(channels=["discussion"]),
        dict(catalog_only=["none"]),
        dict(unresolved=["missing"]),
        dict(conflict="conflict"),
        dict(genres=["idle"]),
        dict(apps=[99999999]),
    ]:
        assert not idx.search(["preview"], SCOPE.model_copy(update=fields), EMPTY)
    selected = lib.pack.notes[keys[0]]
    assert (
        idx.search(
            ["lantern preview"],
            SCOPE.model_copy(update=dict(apps=[lib.pack.apps[keys[0]]], genres=["puzzle"])),
            EMPTY,
            topic=selected.topics[0],
            kind=selected.kind,
            limit=1,
        )
        == keys[:1]
    )
    assert not idx.search(["lantern"], SCOPE, EMPTY, topic="unrelated")
    assert not idx.search(["lantern"], SCOPE, EMPTY, kind="lead")
    assert not idx.search(["the and what"], SCOPE, EMPTY)
    assert not idx.search(["lantern"], SCOPE, EMPTY, limit=0)
    assert not idx.search(["z" * 49], SCOPE, EMPTY)
    with pytest.raises(sqlite3.OperationalError, match="readonly"):
        idx._db.execute("DELETE FROM notes")


def test_no_cross_request_visibility_under_concurrency(studio):
    lib, _ = studio
    idx = Statements(lib.pack)
    ordered = idx.search(["lantern"], SCOPE, EMPTY, limit=15)

    def read(i):
        excluded = ordered[: i % 10]
        visible = idx.search(["lantern"], SCOPE, ReviewState(excluded=excluded), limit=3)
        assert visible == ordered[i % 10 : i % 10 + 3]

    with ThreadPoolExecutor(max_workers=12) as workers:
        list(workers.map(read, range(500)))


@pytest.mark.parametrize(
    "scope",
    [
        dict(apps=[21]),
        dict(revisited=["key"]),
        dict(conflict="conflict"),
        dict(unresolved=["x"]),
        dict(catalog_only=["x"]),
        dict(balanced=True),
        dict(excluded_pins=["key"]),
        dict(channels=[]),
        dict(channels=["review", "store"]),
        dict(channels=["wiki"]),
    ],
)
def test_routes_preserve_complex_scopes(scope):
    assert not reader.supports(CONTEXT | {"scope": CONTEXT["scope"] | scope}, EMPTY)


@pytest.mark.parametrize(
    "change",
    [
        dict(turn=2),
        dict(intent="rules"),
        dict(pins=["key"]),
        dict(game="mine"),
        dict(playtest="observed"),
    ],
)
def test_specific_turns_keep_normal_reader(change):
    assert not reader.supports(CONTEXT | change, EMPTY)
    assert reader.supports(CONTEXT, EMPTY)
    assert not reader.supports(
        CONTEXT, ReviewState(notes={"key": [ReviewNote(id="note", text="private")]})
    )


@pytest.mark.parametrize("ids", [[1, 1], [0, 2], [-1], [True], ["0"], [1.2], list(range(7))])
def test_ranker_cannot_create_duplicate_or_unknown_ids(ids):
    with pytest.raises(ValidationError):
        reader.Shortlist.model_validate(dict(ids=ids), context={"accounts": [[], []]})


def test_complete_data_window_with_quote_and_character_budget(studio):
    lib, keys = studio
    rows, data = reader.window(lib, '\\"' * 1070, keys)
    assert 0 < len(rows) <= 48 and len(rows) == len(data["accounts"])
    assert len(encode(data) + reader.READ + RETRY + reader.REPAIR) <= 12000
    assert all(
        entry[0] == i and entry[-1] == row.statement == lib.pack.notes[row.key].statement
        for i, (row, entry) in enumerate(zip(rows, data["accounts"], strict=True))
    )
    with pytest.raises(ValueError, match="duplicate"):
        reader.window(lib, "what", [keys[0]] * 2)
    other = next(
        k
        for k, n in lib.pack.notes.items()
        if lib.pack.sources[n.source].channel not in reader.PLAYERS
    )
    with pytest.raises(ValueError, match="Unexpected source"):
        reader.window(lib, "what", [other])


@pytest.mark.parametrize(
    "change",
    [
        dict(action="Check the lantern preview"),
        dict(action="ing the lantern"),
        dict(action="checking the lan"),
        dict(outcome="  "),
        dict(action=None),
        dict(action="chose"),
        dict(outcome="preview, one player"),
        dict(outcome="took the longer path"),
        dict(outcome="the"),
    ],
)
def test_unbound_or_overlapping_span_can_only_downgrade(studio, change):
    lib, keys = studio
    result = reader.read(lib, Script(CHOICE | change), [], "Why?", pool(keys), keys[:1], EMPTY)
    assert result.decision.status == "insufficient" and result.reading.reason == "unbound_spans"
    assert not result.reading.spans_checked and not result.reading.action
    assert result.decision.references[0].excerpt == STORY


@pytest.mark.parametrize("refine", ["", " ", 44, "a" * 151, "no\nway", ["query"]])
def test_optional_refinement_cannot_overrule_support(studio, refine):
    lib, keys = studio
    result = reader.read(
        lib, Script(CHOICE | dict(refine=refine)), [], "why", pool(keys), keys[:1], EMPTY
    )
    assert result.reading.refine is None
    assert result.reading.spans_checked and result.reading.fit == "direct"


def test_rerank_call_knows_only_rows_and_question_then_reads_full_selected_statement(studio):
    lib, keys = studio
    script = Script({"ids": [4, 0]}, CHOICE | dict(id=1), dict(missing=None))
    receipts = []
    trial = pool(keys[:15])
    candidates, kept = reader.rerank(lib, script, receipts, "Why?", trial, keys[:15], EMPTY)
    result = reader.read(lib, script, receipts, "Why?", trial, kept, EMPTY)
    result, decision = advisor._verify(script, receipts, "Why?", result)
    assert candidates == keys[:15] and kept == [keys[4], keys[0]]
    assert result.reading.position == 2 and result.reading.key == keys[0] and decision == "accepted"
    assert result.decision.references[0].excerpt == STORY
    assert [r.stage for r in receipts] == ["rerank", "read-accounts", "support"]
    assert set(script.calls[0][1]) == {"ask", "accounts"}
    assert script.calls[-1][1] == dict(question="Why?", statement=STORY)


@pytest.mark.parametrize(
    "messages, expected",
    [
        ([dict(missing="whether this was timed")], "missing_link"),
        ([dict(missing="bad gap"), dict(fail=True)], "unverified"),
    ],
)
def test_independent_verifier_keeps_record_and_downgrades(studio, messages, expected):
    lib, keys = studio
    script = Script(CHOICE, *messages)
    result = reader.read(lib, script, [], "Why?", pool(keys), keys[:1], EMPTY)
    checked, verdict = advisor._verify(script, [], "Why?", result)
    assert checked.reading.fit == "partial" and verdict == expected
    assert checked.reading.spans_checked and checked.decision.status == "insufficient"
    assert checked.decision.references == result.decision.references
    assert checked.reading.gap in checked.decision.answer


def test_empty_shortlist_cannot_trigger_further_generation(studio):
    lib, keys = studio
    script = Script({"ids": []})
    result, trail = advisor.assess(lib, script, [], "Why?", pool(keys), EMPTY)
    assert not trail.shortlist and trail.candidates
    assert result.reading.fit == "none" and not result.decision.references
    assert result.decision.status == "insufficient" and len(script.calls) == 1
    assert trail.verification == "not_required"
    assert reader.rerank(lib, Script(), [], "Why?", pool(keys), keys[:6], EMPTY) == (
        keys[:6],
        keys[:6],
    )
    with pytest.raises(ValueError):
        reader.candidates(lib, replace(pool(keys), pins=keys[:1]), EMPTY)
    assert not reader.candidates(lib, replace(pool(keys), rankings=[]), EMPTY)


def test_malformed_selection_or_rank_cannot_reach_a_third_attempt(studio):
    lib, keys = studio
    for name, fn in [("read-accounts", reader.read), ("rerank", reader.rerank)]:
        script = Script({}, {}, CHOICE)
        with pytest.raises(RuntimeError, match="invalid answer"):
            fn(lib, script, [], "why", pool(keys), keys[:12], EMPTY)
        assert [k for k, _ in script.calls] == [name, name]


def test_exclusions_and_scope_checked_before_dispatch(studio):
    lib, keys = studio
    for fn in (reader.read, reader.rerank):
        for scope, review in [
            (SCOPE, ReviewState(excluded=[keys[1]])),
            (SCOPE.model_copy(update=dict(genres=["idle"])), EMPTY),
            (SCOPE.model_copy(update=dict(channels=["wiki"])), EMPTY),
        ]:
            script = Script()
            with pytest.raises(ValueError):
                fn(lib, script, [], "why", pool(keys, scope), keys[:10], review)
            assert script.calls == []
