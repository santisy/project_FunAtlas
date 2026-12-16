"""Offline source recovery checks. Only ranking and provider completions are scripted."""

import json
from contextlib import nullcontext
from copy import deepcopy

import pytest

from funatlas.encoder_assets import MODEL_REV
from funatlas.studio import design_evidence, source_review
from funatlas.studio.design_dialogue import planner_input
from funatlas.studio.design_evidence import Scope, scope_for
from funatlas.studio.engine import Prior, Request, advise
from funatlas.studio.fieldwork import expanded_pack
from funatlas.studio.indexing import edition_id
from funatlas.studio.retrieval import Matches, Ranking
from funatlas.studio.service import Library
from scripts.studio import reference_recovery, reference_release
from scripts.studio.field.audit import lines
from scripts.studio.host import digest
from scripts.studio.reference_check import DEST
from scripts.studio.v4_dialogue_live import validate_receipts, verify_turn
from tests.studio.test_v4_dialogue import PATCH, PLAN, PLAYER, TITLE, Script

ASK = Request(question="What did this update do?", app=TITLE, genre="deckbuilder")
SOURCE = {**PLAN, "intent": "source", "roles": ["review"], "searches": []}
MISS = {"status": "insufficient", "answer": "This account does not specify the change."}
REFINE = {"query": "Cards created when playing a card", "channel": None}


def cited(key, *, partial=False):
    return {
        "status": "insufficient" if partial else "explanation",
        "answer": "One interaction is documented, but its effect on enjoyment is unknown.",
        "references": [{"key": key, "connection": "What should the same action cost here?"}],
    }


@pytest.fixture(scope="module")
def corpus():
    return expanded_pack()


@pytest.fixture
def offline(corpus, monkeypatch):
    monkeypatch.setattr(Library, "read", lambda self: nullcontext())
    return Library(corpus, edition_id(corpus, MODEL_REV), None, None)


def rankings(monkeypatch, *windows):
    """Use real scoping, evidence selection and provenance without opening a database."""
    queries = []

    def rank(conn, lib, phrase, **filters):
        keys = windows[len(queries)]
        queries.append((phrase, filters))
        return Ranking(list(keys), [], Matches({}, {}, False), {})

    monkeypatch.setattr(design_evidence, "rank", rank)
    return queries


@pytest.mark.parametrize("errors", [0, 1, 2, 3])
def test_alternate_planner_needs_two_rejected_completions(corpus, errors):
    malformed = {**SOURCE, "keep": [99]}
    tape = Script(*([malformed] * errors), SOURCE)
    receipts = []
    plan, kept = source_review.interpret(tape, receipts, ASK, [], corpus)
    assert plan.intent == "source" and kept[0].text == ASK.question
    assert len(receipts) == len(tape.calls) == errors + 1
    rows = [r.model_dump() for r in receipts]
    data, _ = planner_input(ASK, [], corpus)
    validate_receipts(rows[:2], "understand", data)
    if errors >= 2:
        validate_receipts(rows[2:], "understand", data, alternate=True)


def test_invalid_alternate_plan_stops_after_its_own_repair(corpus):
    tape = Script({}, {}, {}, {}, SOURCE)
    receipts = []
    with pytest.raises(RuntimeError, match="invalid answer"):
        source_review.interpret(tape, receipts, ASK, [], corpus)
    assert len(receipts) == len(tape.calls) == 4


@pytest.mark.parametrize(
    ("completed", "stage"),
    [
        ([], "understand"),
        ([{}], "understand"),
        ([{}, {}], "understand"),
        ([SOURCE, MISS], "refine"),
        ([SOURCE, MISS, {}], "refine"),
        ([SOURCE, MISS, REFINE], "answer"),
    ],
)
def test_transport_error_never_triggers_schema_repair(offline, monkeypatch, completed, stage):
    rankings(monkeypatch, [PLAYER], [PATCH])
    tape, failures = Script(*completed), []

    def interrupted(actual, body):
        if len(tape.calls) < len(completed):
            return tape(actual, body)
        failures.append(actual)
        raise RuntimeError("Transport interrupted")

    with pytest.raises(RuntimeError, match="Transport interrupted"):
        advise(offline, interrupted, ASK)
    assert failures == [stage]


@pytest.mark.parametrize("selection", [{"app": 1811990}, {"genre": "puzzle"}, {"channel": "wiki"}])
def test_incompatible_source_pin_fails_before_planning(offline, selection):
    tape = Script()
    request = Request(question=ASK.question, pins=[PLAYER], **selection)
    with pytest.raises(ValueError, match=r"different game|requested genre|requested channel"):
        advise(offline, tape, request)
    assert not tape.calls


@pytest.mark.parametrize("reopen", [False, True])
def test_no_substitution_for_explicit_or_reopened_source(offline, monkeypatch, reopen):
    queries = rankings(monkeypatch, [])
    history = []
    if reopen:
        history = [
            Prior(question="What was observed?", answer="A review.", memory="", cited=[PLAYER])
        ]
    request = Request(question=ASK.question, pins=[] if reopen else [PLAYER])
    tape = Script(
        {**SOURCE, "revisit": [0] if reopen else []}, {**MISS, "revision": "Still unknown."}
    )
    result = advise(offline, tape, request, history)
    assert result.source_review is None and result.retrieved == [PLAYER]
    assert result.grounding.scope.revisited == ([PLAYER] if reopen else [])
    assert len(queries) == 1 and [r.stage for r in result.receipts] == ["understand", "answer"]


def test_unsafe_scopes_cannot_be_retried(corpus):
    app = next(k for k in corpus.catalog if k not in corpus.anchors and k not in corpus.candidates)
    listing = scope_for(corpus, designer_text="", titles=[], roles=[], app=app, channel=None)
    assert listing.catalog_only == [corpus.catalog[app].title]
    assert not source_review.may_refine(Request(question=ASK.question, app=app), listing, corpus)
    scope = Scope(apps=[TITLE], channels=["review"], excluded_pins=[], unresolved=[])
    assert source_review.may_refine(ASK, scope, corpus)
    for field in (
        {"conflict": "Incompatible genre"},
        {"unresolved": ["An ambiguous title"]},
        {"excluded_pins": [PLAYER]},
        {"apps": [max(corpus.catalog) + 1]},
    ):
        assert not source_review.may_refine(ASK, scope.model_copy(update=field), corpus)


@pytest.mark.parametrize(
    ("apps", "same_game", "explicit", "proposed", "expected"),
    [
        ([TITLE], False, None, None, ["review"]),
        ([], True, None, None, ["review"]),
        ([TITLE, 1811990], True, None, "review", ["review"]),
        ([TITLE], True, None, "review", []),
        ([TITLE], True, None, None, []),
        ([TITLE], True, None, "players", ["discussion", "review"]),
        ([TITLE], True, "review", "announcement", ["review"]),
        ([TITLE], True, "review", None, ["review"]),
    ],
)
def test_only_a_repeated_inference_for_one_game_can_open_the_channel(
    apps, same_game, explicit, proposed, expected
):
    request = Request(question=ASK.question, genre="deckbuilder", channel=explicit)
    initial = Scope(
        apps=apps, genres=["deckbuilder"], channels=["review"], excluded_pins=[], unresolved=[]
    )
    actual = source_review.constrained(initial, request, proposed, same_game=same_game)
    assert actual == initial.model_copy(update={"channels": expected})
    assert initial.channels == ["review"]


@pytest.mark.parametrize("channel", [None, "review"])
def test_no_refinement_after_an_empty_open_or_explicit_search(offline, monkeypatch, channel):
    queries = rankings(monkeypatch, [])
    request = ASK.model_copy(update={"channel": channel})
    result = advise(offline, Script({**SOURCE, "roles": []}, MISS), request)
    assert result.status == "insufficient" and result.source_review is None
    assert len(queries) == 1 and not result.retrieved


def test_explicit_channel_survives_a_conflicting_second_query(offline, monkeypatch):
    request = ASK.model_copy(update={"channel": "review"})
    queries = rankings(monkeypatch, [PLAYER], [PLAYER])
    tape = Script(SOURCE, MISS, {**REFINE, "channel": "announcement"})
    trace = advise(offline, tape, request).source_review
    assert trace.outcome == "no_new_records" and trace.channel == "announcement"
    assert trace.original_scope == trace.next_scope
    assert [f["channels"] for _, f in queries] == [["review"], ["review"]]


@pytest.mark.parametrize(("intent", "draft"), [("source", cited(PLAYER)), ("design", MISS)])
def test_refinement_is_reserved_for_unresolved_source_questions(
    offline, monkeypatch, intent, draft
):
    queries = rankings(monkeypatch, [PLAYER])
    result = advise(offline, Script({**SOURCE, "intent": intent}, draft), ASK)
    assert result.status == draft["status"] and result.source_review is None
    assert len(queries) == 1


@pytest.mark.parametrize(
    ("attempts", "second", "outcome"),
    [
        ([{"query": None, "channel": None}], None, "no_search"),
        ([{}, {}], None, "unavailable"),
        ([REFINE], [], "no_new_records"),
        ([REFINE], [PLAYER], "no_new_records"),
        ([REFINE, {}, {}], [PATCH], "unavailable"),
        ([REFINE, cited(PLAYER)], [PLAYER, PATCH], "still_missing"),
        ([REFINE, cited(PATCH, partial=True)], [PATCH], "still_missing"),
    ],
)
def test_rejected_refinement_preserves_original_answer_and_provenance(
    offline, monkeypatch, attempts, second, outcome
):
    queries = rankings(monkeypatch, [PLAYER], second)
    draft = cited(PLAYER, partial=True)
    result = advise(offline, Script(SOURCE, draft, *attempts), ASK)
    trace = result.source_review
    assert trace.outcome == outcome and len(queries) == (1 if second is None else 2)
    assert trace.original_citations == trace.original_keys == result.retrieved == [PLAYER]
    assert result.grounding.scope == trace.original_scope and result.status == "insufficient"
    assert result.searches == trace.original_searches and result.answer == draft["answer"]
    assert [origin.key for origin in result.grounding.origins] == [PLAYER]


@pytest.mark.parametrize("resolved", [False, True])
def test_partial_replacement_requires_one_resolved_game(offline, monkeypatch, resolved):
    rankings(monkeypatch, [PLAYER], [PATCH])
    request = ASK if resolved else Request(question=ASK.question)
    tape = Script(SOURCE, MISS, {**REFINE, "channel": "announcement"}, cited(PATCH, partial=True))
    result = advise(offline, tape, request)
    assert result.status == "insufficient"
    assert result.source_review.outcome == ("partial" if resolved else "still_missing")
    assert result.retrieved == ([PATCH] if resolved else [PLAYER])
    assert [r.key for r in result.references] == ([PATCH] if resolved else [])


def test_adopted_answer_uses_only_the_second_window(offline, monkeypatch):
    queries = rankings(monkeypatch, [PLAYER], [PATCH])
    result = advise(offline, Script(SOURCE, MISS, REFINE, cited(PATCH)), ASK)
    trace = result.source_review
    assert trace.outcome == "new_citation" and result.status == "explanation"
    assert trace.original_keys == [PLAYER] and not trace.original_citations
    assert trace.next_keys == result.retrieved == [PATCH]
    assert trace.next_scope == result.grounding.scope and trace.next_scope.channels == []
    assert trace.original_searches == [ASK.question] and result.searches == [REFINE["query"]]
    assert [f["channels"] for _, f in queries] == [["review"], None]
    assert all(f["apps"] == [TITLE] and f["genres"] == ["deckbuilder"] for _, f in queries)
    assert (
        result.references[0].excerpt
        == result.sources[0].statement
        == offline.pack.notes[PATCH].statement
    )
    origin = result.grounding.origins[0]
    assert origin.key == PATCH and origin.source == "announcement"
    assert origin.digest == offline.pack.notes[PATCH].digest
    assert result.prior(ASK.question).cited == [PATCH]


@pytest.fixture(scope="module")
def quality():
    return json.loads((DEST / "quality.json").read_bytes())


@pytest.mark.parametrize(
    ("name", "section", "marks"),
    [("followup", "first", "judgments.tsv"), ("roles", "same_game", "role-judgments.tsv")],
)
def test_public_boundary_assessments_bind_their_own_transcript(quality, name, section, marks):
    rows = list(lines(DEST / f"{name}.jsonl"))
    assert digest(rows) == quality[section]["transcript"]
    panels = reference_recovery.assessment(rows, versions=name == "roles")
    assert reference_release.judgments(panels, DEST / marks) == quality[section]["review"]
    with pytest.raises(ValueError, match="Invalid source assessment"):
        reference_release.judgments(panels[::-1], DEST / marks)


@pytest.mark.parametrize(
    ("name", "ident", "policy", "path", "replacement", "error"),
    [
        ("followup", "r20", True, ("source_review", "original_citations"), [PLAYER], "Unbound"),
        ("followup", "r20", True, ("source_review", "outcome"), "new_citation", "no new evidence"),
        ("roles", "r08", "same_game", ("source_review", "next_scope", "apps"), [TITLE], "filter"),
        ("roles", "r08", "same_game", ("source_review", "next_keys", 0), PLAYER, "reference game"),
        ("roles", "r08", "same_game", ("searches", 0), "An invented search", "second window"),
        ("roles", "r08", "same_game", ("receipts", 2, "input_sha256"), "0" * 64, "input mismatch"),
        (
            "rolecheck",
            "q15",
            "same_game",
            ("grounding", "origins", 0, "digest"),
            "0" * 64,
            "source link",
        ),
        (
            "rolecheck",
            "q15",
            "same_game",
            ("references", 0, "excerpt"),
            "A forged claim",
            "Unsupported citation",
        ),
    ],
)
def test_archived_turns_reject_tampering(corpus, name, ident, policy, path, replacement, error):
    """Replay only the affected turn from each historical policy, without rerunning the study."""
    row = next(r for r in lines(DEST / f"{name}.jsonl") if r.get("id", r.get("label")) == ident)
    request = Request(**row["request"])
    result, _ = verify_turn(corpus, request, [], row["response"], source_policy=policy)
    assert result.source_review is not None
    modified = deepcopy(row["response"])
    target = modified
    for part in path[:-1]:
        target = target[part]
    target[path[-1]] = replacement
    with pytest.raises(ValueError, match=error):
        verify_turn(corpus, request, [], modified, source_policy=policy)


def test_rolecheck_binds_recovered_sources_to_public_inspections(corpus, quality, monkeypatch):
    report = reference_release.incident(corpus, "rolecheck", "same_game")
    assert report == quality["incidents"]["rolecheck"]
    assert report["new_references"] == ["q08", "q15"]
    rows = list(lines(DEST / "rolecheck.jsonl"))
    next(r for r in rows if r["label"] == "q08")["inspection"] = "0" * 64
    monkeypatch.setattr(reference_release, "lines", lambda path: iter(rows))
    with pytest.raises(ValueError, match="Citation inspection mismatch"):
        reference_release.incident(corpus, "rolecheck", "same_game")
