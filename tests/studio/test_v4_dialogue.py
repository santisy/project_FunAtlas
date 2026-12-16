"""Offline protocol checks. Scripted completions do not count as model evaluations."""

import asyncio
import json
from copy import deepcopy
from dataclasses import replace
from datetime import UTC, datetime

import pytest
from hypothesis import given
from hypothesis import strategies as st
from mcp import Client
from pydantic import ValidationError

from funatlas.encoder_assets import MODEL_REV
from funatlas.flash import MODEL, Completion, Usage, request_digest
from funatlas.studio.billing import FINGERPRINT
from funatlas.studio.design_context import Contrast, DesignerLine, carry, designer_lines, mentions
from funatlas.studio.design_dialogue import Decision, ResearchPlan, offer, plan_turn, planner_input
from funatlas.studio.design_evidence import (
    channels_for,
    combine,
    provenance,
    scope_for,
    select,
    validate_pins,
)
from funatlas.studio.design_mcp import server
from funatlas.studio.discovery import describe
from funatlas.studio.engine import Prior, Request, advise
from funatlas.studio.fieldwork import EXPANDED
from funatlas.studio.indexing import edition_id
from funatlas.studio.records import Experience
from funatlas.studio.retrieval import Matches, Ranking, rank
from funatlas.studio.sources import Discussion
from scripts.studio.host import digest
from scripts.studio.v4_dialogue_blind import check_mask, mask, score
from scripts.studio.v4_dialogue_live import run_case, verify_turn
from scripts.studio.v4_dialogue_retrieval import prepare

PATCH = "spire-patch02-g"
PLAYER = "spire-en11-2"
TITLE = 646570
PLAN = {
    "searches": ["deckbuilder character and story"],
    "memory": "Designing an opening choice.",
    "intent": "design",
    "keep": [0],
}
BASE = {"status": "explanation", "answer": "A choice can leave fewer later options."}
PROBE = {
    "assumption": "Both rewards fit the deck.",
    "hold_fixed": "Keep the same cards and costs.",
    "prediction": "More players can state what they will give up.",
    "rival_prediction": "There is no change in their recall of costs.",
}


class Script:
    def __init__(self, *rows):
        self.rows = iter(rows)
        self.calls = []

    def __call__(self, stage, body):
        data = json.loads(body["messages"][1]["content"])
        self.calls.append((stage, data))
        return Completion(
            input_sha256=request_digest(body),
            requested_at=datetime.now(UTC),
            model=MODEL,
            fingerprint=FINGERPRINT,
            ms=1,
            finish="stop",
            usage=Usage(prompt_tokens=60, completion_tokens=5),
            content=json.dumps(next(self.rows)),
        )


@pytest.fixture
def expanded(library):
    # The disposable schema uses old source fixtures. Only exercise v0.4 control flow here.
    return replace(
        library,
        pack=replace(library.pack, plan=library.pack.plan.model_copy(update={"pack": EXPANDED})),
    )


@given(st.text(min_size=1, max_size=2200))
def test_history_contains_only_literal_designer_text(text):
    lines = designer_lines([], 2, "", text, "")
    assert all(line.text in text and line.turn == 2 for line in lines)
    assert len(carry(lines, list(range(len(lines))))) <= 6


def test_history_updates_preserve_origin_without_promoting_previous_suggestion():
    past = designer_lines([], 1, "No coins. No rerolls.", "Should I add rewards?", "")
    observations = designer_lines(past, 2, "No coins.", "One reroll is now free.", "I paused.")
    kept = carry(observations, [0, 3, 4, 5])
    assert [x.text for x in kept] == ["No coins.", "One reroll is now free.", "I paused."]
    assert all(x.turn == 2 for x in kept) and kept[2].field == "observation"
    with pytest.raises(ValueError, match="turn number"):
        designer_lines(kept, 2, "", "Question", "")
    with pytest.raises(ValidationError, match="existing"):
        ResearchPlan.model_validate({**PLAN, "keep": [3]}, context={"lines": [1]})
    with pytest.raises(ValidationError, match="previous citation"):
        ResearchPlan.model_validate({**PLAN, "revisit": [0]}, context={"lines": [1]})


def test_oversized_keep_candidates_use_normal_carry_without_a_retry():
    request = Request(
        brief="One selection. Two orders. The next card wraps. Cards swap. Leftovers are safe. No edits.",
        question="What should change? Compare the complaint. What was observed? What would reverse this?",
    )
    _, lines = planner_input(request, [])
    assert len(lines) == 10
    proposed = list(range(10))
    model = Script({**PLAN, "keep": proposed})
    receipts = []
    plan, retained = plan_turn(model, receipts, request, [])
    assert plan.keep == proposed and retained == lines[-6:]
    assert len(receipts) == len(model.calls) == 1
    assert ResearchPlan.model_validate(plan.model_dump(), context=model.calls[0][1]) == plan


@pytest.mark.parametrize("invalid", [True, False, -1, 10, "1", 1.0, None])
def test_invalid_indices_after_the_sixth_are_never_truncated(invalid):
    data = {**PLAN, "keep": [*range(10), invalid]}
    with pytest.raises(ValidationError):
        ResearchPlan.model_validate(data, context={"lines": list(range(10))})
    with pytest.raises(ValidationError, match="existing"):
        ResearchPlan.model_validate(PLAN)


def test_shape_and_number_guards():
    question = "One two-cost card out of ten, five drawn."
    q = DesignerLine(turn=1, field="question", text=question)
    observation = DesignerLine(turn=1, field="observation", text="Waited 3 seconds.")
    assert mentions([1, 2, 5, 10], [q])
    assert not mentions([1, 2, 3, 5, 10], [q, observation])
    with pytest.raises(ValidationError, match="different"):
        Contrast(**{**PROBE, "prediction": PROBE["rival_prediction"].upper()})
    with pytest.raises(ValidationError, match="contrasting"):
        Decision.model_validate({**BASE, "status": "proposal"})
    with pytest.raises(ValidationError, match="insufficient"):
        Decision.model_validate(BASE, context={"intent": "source"})
    with pytest.raises(ValidationError):
        Request(question="Test", channel="unrestricted")
    with pytest.raises(ValidationError):
        Request(question="Test", app=True)


def test_repeated_brief_has_stable_prefix_with_latest_origin():
    request = Request(brief="No undo. One tap.", question="What if we show the cost?")
    data, current = planner_input(request, [])
    prior = Prior(question=request.question, answer="Add coins.", memory="", context=current)
    new, lines = planner_input(
        Request(brief=request.brief, question="There are no coins."), [prior]
    )
    assert new["lines"][:3] == data["lines"]
    assert new["turns"] == [2, 2, 1, 2]
    assert not any(line.text == "Add coins." for line in lines)
    assert new["previous_suggestion"] == "Add coins."


@pytest.mark.parametrize("claim", ["Retention was 17%.", "It changed in 1.9.7."])
def test_source_numbers_must_come_from_cited_records(claim):
    reference = {"key": PATCH, "excerpt": "A card changed.", "connection": "What changed?"}
    context = {
        "intent": "source",
        "evidence": [
            {"key": PATCH, "statement": reference["excerpt"], "version": "1.2.3"},
            {"key": "other", "statement": claim},
        ],
    }
    with pytest.raises(ValidationError, match="rate or version"):
        Decision.model_validate(
            {**BASE, "answer": claim, "references": [reference]}, context=context
        )
    Decision.model_validate(
        {**BASE, "answer": "A card changed in 1.2.3.", "references": [reference]}, context=context
    )


def test_explicit_and_inferred_scope_are_distinct(pack):
    assert channels_for(["players", "review"]) == ["discussion", "review"]
    validate_pins(pack, [PLAYER], TITLE, "players")
    for pins, app, channel in [
        ([PLAYER, PLAYER], None, None),
        ([PATCH], None, "players"),
        ([PLAYER], 1811990, None),
        (["unseen"], None, None),
    ]:
        with pytest.raises(ValueError):
            validate_pins(pack, pins, app, channel)
    explicit = scope_for(
        pack,
        designer_text="In Wildfrost, what did a player report?",
        titles=["Wildfrost"],
        roles=["players"],
        app=TITLE,
        channel="announcement",
    )
    assert explicit.apps == [TITLE] and explicit.channels == ["announcement"]
    inferred = scope_for(
        pack,
        designer_text="In StS, did a reviewer like the story?",
        titles=["StS", "Wildfrost"],
        roles=["review"],
        app=None,
        channel=None,
        pins=[PATCH, PLAYER],
    )
    assert inferred.apps == [TITLE] and inferred.excluded_pins == [PATCH]


def test_field_titles_and_sequels_do_not_hijack_common_phrases(pack):
    extra = {}
    for app in (4631120, 1585910, 5497060, 1557740):
        title = pack.catalog[app].title
        extra[app] = pack.games[TITLE].model_copy(
            update={"name": title, "alias": title[:50], "key": f"g{app}", "app_id": app}
        )
    corpus = replace(pack, games=pack.games | extra)

    def selected(query, named):
        return scope_for(
            corpus,
            designer_text=query,
            titles=named,
            roles=[],
            app=None,
            channel=None,
            question=query,
            intent="source",
        ).apps

    for query, phrase in [
        ("Does drawing more help a dead hand?", "Dead Hand"),
        ("I spent the last card. What next?", "Last Card"),
        ("Roll one die to set the fee.", "Roll"),
        ("What changes between rounds?", "ROUNDS"),
    ]:
        assert not corpus.names.match(query)
        assert not selected(query, [phrase])
    assert selected("In Dead Hand, what did a player report?", ["Dead Hand"]) == [4631120]
    assert selected('What changed in "roll"?', []) == [1585910]
    assert selected("What changed in Slay the Spire 2?", ["Slay the Spire"]) == [2868840]
    assert selected("What about AppID 4631120?", []) == [4631120]


def test_prototype_scope_reaches_both_writer_and_source_card(pack):
    note = pack.notes[PLAYER]
    old = pack.sources[note.source]
    locator = Discussion(site="itch", post="130000", thread="first", build="demo_or_prototype")
    forum = old.model_copy(
        update={
            "channel": "discussion",
            "discussion": locator,
            "recommended": None,
            "early_access": None,
        }
    )
    corpus = replace(pack, sources=pack.sources | {note.source: forum})
    rows = describe(corpus, "0" * 64, [PLAYER]).records
    scope = scope_for(
        corpus,
        designer_text="",
        titles=[],
        roles=["discussion"],
        app=None,
        channel=None,
        pins=[PLAYER],
        intent="source",
    )
    assert scope.apps == [TITLE]
    data = {"prior": [], "pins": [PLAYER]}
    assert offer(corpus, rows, data) == rows
    item = data["evidence"][0]
    origin = provenance(corpus, scope, rows, [PLAYER], "source").origins[0]
    assert item["platform"] == origin.platform == "itch"
    assert item["build"] == origin.build == "demo_or_prototype"
    assert origin.url == locator.url
    assert "url" not in item


def test_rewrites_cannot_outvote_query_by_repetition():
    direct = Ranking(["a"], ["a"], Matches({}, {}, False), {})
    expansion = Ranking(["b"], ["b"], Matches({}, {}, False), {})
    fused = combine([direct, expansion])
    assert combine([direct, expansion, expansion, expansion]) == fused
    assert fused["a"] > fused["b"]


def test_diversity_is_a_tiebreaker_and_stance_remains_local(pack):
    candidates = [n for n in pack.notes.values() if n.kind == "reaction"]
    a, b, c = list({pack.apps[n.key]: n for n in candidates}.values())[:3]

    def marked(note, stance):
        return note.model_copy(
            update={
                "experience": Experience(
                    mechanic="Opening offers", stance=stance, review="model-checked"
                )
            }
        )

    rows = [marked(a, "negative"), marked(b, "negative"), marked(c, "positive")]
    test_pack = replace(pack, notes={**pack.notes, **{n.key: n for n in rows}})
    scores = {a.key: 1, b.key: 0.97, c.key: 0.95}
    assert select(test_pack, scores, [], 2) == [a.key, c.key]
    assert select(test_pack, scores, [], 2, diverse=False) == [a.key, b.key]
    assert select(test_pack, {**scores, c.key: 0.01}, [], 2) == [a.key, b.key]
    assert select(test_pack, scores, [c.key], 2)[0] == c.key


def test_provenance_never_binds_a_source_that_was_not_offered(pack):
    rows = describe(pack, "0" * 64, [PLAYER]).records
    scope = scope_for(pack, designer_text="", titles=[], roles=[], app=None, channel=None)
    trace = provenance(pack, scope, rows, [PLAYER], "source")
    assert trace.supplied == {"review": 1} and trace.status == "cited"
    assert trace.origins[0].url == rows[0].url
    with pytest.raises(KeyError):
        provenance(pack, scope, rows, [PATCH], "source")


def test_planner_replay_shares_only_the_public_request():
    request = Request(brief="A locked card costs a turn.", question="What if it were free?")
    plans = {}
    model = Script(PLAN)
    identifier, result = prepare(request, plans, model)
    assert prepare(request, plans, None) == (identifier, result)
    assert model.calls[0][1] == planner_input(request, [])[0]
    plans[identifier]["receipts"][0]["input_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="receipt mismatch"):
        prepare(request, plans, None)


def test_masked_writer_comparison_omits_receipts_and_checks_the_assignment(tmp_path):
    pair = {
        "request": {"question": "What would you change?"},
        "response": {**BASE, "references": [{"key": PLAYER}], "receipts": [{"private": True}]},
        "withheld": {"decision": {**BASE, "answer": "Keep the reward."}},
    }
    records = {"test": [pair]}
    mask(tmp_path, records)
    shown, seed = check_mask(tmp_path, records)
    assert PLAYER not in json.dumps(shown) and "private" not in json.dumps(shown)
    verdict = {"passes": [True, True, False, True], "note": "Synthetic protocol check."}
    review = {
        "panels_sha256": digest(shown),
        "cases": {"test": {"left": verdict, "right": verdict}},
    }
    assert score(shown, seed, review)["scores"]["test"] == {"response": 3, "withheld": 3}
    pair["response"]["answer"] = "Changed."
    with pytest.raises(ValueError, match="Presentation"):
        check_mask(tmp_path, records)


@pytest.mark.db
@pytest.mark.parametrize(
    "channel,allowed",
    [
        ("announcement", {"change"}),
        ("players", {"report", "reaction", "attribution"}),
        ("store", {"lead"}),
    ],
)
def test_scoped_database_ranking(expanded, channel, allowed):
    model = Script(PLAN, BASE)
    result = advise(expanded, model, Request(question="Which cards can I play?", channel=channel))
    supplied = model.calls[1][1]["evidence"]
    assert supplied and {r["kind"] for r in supplied} <= allowed
    assert result.retrieved == [r["key"] for r in supplied]
    assert result.grounding.status == "uncited"


@pytest.mark.db
@pytest.mark.model
def test_vector_path_obeys_sparse_channel_filter(encoded):
    lib, _ = encoded
    with lib.read() as conn:
        result = rank(conn, lib, "card", study=False, mode="vector", channels=["announcement"])
        missing = rank(conn, lib, "card", study=False, channels=["discussion"])
    assert result.vector and all(k in lib.pack.changes for k in result.vector)
    assert not missing.vector and not missing.lexical


@pytest.mark.db
def test_no_title_match_does_not_widen_even_with_a_pin(expanded):
    query = "Give recent comments about My Unrealized Teapot."
    scope = {**PLAN, "intent": "source", "roles": ["players"], "titles": ["My Unrealized Teapot"]}
    model = Script(scope, BASE, {"status": "insufficient", "answer": "No matching game."})
    answer = advise(expanded, model, Request(question=query, pins=[PLAYER]))
    assert len(model.calls) == 3
    assert not model.calls[1][1]["evidence"]
    assert answer.status == "insufficient" and not answer.sources
    assert answer.grounding.scope.unresolved == ["My Unrealized Teapot"]
    assert answer.grounding.scope.excluded_pins == [PLAYER]
    assert answer.grounding.status == "no_candidates"


@pytest.mark.db
def test_invalid_explicit_pin_rejected_before_cost_and_draw_numbers_need_designer(expanded):
    draw = dict(deck=10, hand=5, a=2, b=2, cost_a=1, cost_b=2, energy=3)
    model = Script({**PLAN, "draw": draw}, BASE)
    with pytest.raises(ValueError, match="channel"):
        advise(expanded, model, Request(question="Help", channel="players", pins=[PATCH]))
    assert not model.calls
    answer = advise(expanded, model, Request(question="What if I wanted a guarantee?"))
    assert answer.calculation is None and "calculation" not in model.calls[1][1]


@pytest.mark.db
def test_rules_only_turn_and_corrected_draw_replay(expanded):
    lib = replace(expanded, edition=edition_id(expanded.pack, MODEL_REV))
    draw = dict(deck=10, hand=5, a=2, b=2, cost_a=1, cost_b=2, energy=3)
    request = Request(
        question="Ten cards, five drawn, two one-cost setups, two two-cost payoffs and three energy. Can I pay?"
    )
    edit = Request(question="Correction. Starting energy is two.")
    rules = {**PLAN, "intent": "rules", "draw": draw, "keep": [0, 1]}
    model = Script(
        rules,
        BASE,
        {**rules, "draw": {**draw, "energy": 2}, "keep": [0, 3]},
        {**BASE, "revision": "The lower budget prevents the second payment."},
    )
    first = advise(lib, model, request)
    assert not first.searches and not first.retrieved
    assert first.grounding.status == "rules_only" and first.calculation.payable_hands == "146"
    history = [first.prior(request.question)]
    updated = advise(lib, model, edit, history)
    assert updated.calculation.payable_hands == "0"
    assert updated.payment.after_b is None
    assert verify_turn(lib.pack, request, [], first.model_dump())[0] == first
    assert verify_turn(lib.pack, edit, history, updated.model_dump())[0] == updated


@pytest.mark.db
def test_receipt_reconstruction_detects_changes_to_inputs_and_provenance(expanded):
    # Use the vector edition identifier for a pinned fixture. No quality score is inferred.
    lib = replace(expanded, edition=edition_id(expanded.pack, MODEL_REV))
    request = Request(question="What did this reviewer say?", pins=[PLAYER], channel="review")
    ref = {"key": PLAYER, "connection": "What would your player choose?"}
    model = Script(
        {**PLAN, "keep": [100]}, {**PLAN, "intent": "source"}, BASE, {**BASE, "references": [ref]}
    )
    response = advise(lib, model, request)
    body = response.model_dump()
    assert len(response.receipts) == 4
    result, data = verify_turn(lib.pack, request, [], body, source_policy=True)
    assert result == response and data == model.calls[-1][1]
    bad = deepcopy(body)
    bad["grounding"]["origins"][0]["url"] = "https://invalid.example.test/"
    with pytest.raises(ValueError, match="source link"):
        verify_turn(lib.pack, request, [], bad, source_policy=True)
    with pytest.raises(ValueError, match="input mismatch"):
        verify_turn(
            lib.pack,
            request.model_copy(update={"observation": "I played."}),
            [],
            body,
            source_policy=True,
        )


@pytest.mark.db
def test_challenge_reopens_bound_note_and_rejects_stale_source(expanded):
    lib = replace(expanded, edition=edition_id(expanded.pack, MODEL_REV))
    question = Request(question="What did the reviewer say?", pins=[PLAYER])
    objection = Request(question="Check that reviewer again. Does this account prove causation?")
    change = Request(question="Switch to developer statements.", channel="announcement")
    cited = {**BASE, "references": [{"key": PLAYER, "connection": "What could you test?"}]}
    challenge = {**PLAN, "intent": "source", "revisit": [0]}
    model = Script(
        PLAN,
        cited,
        challenge,
        {**cited, "revision": "One account cannot establish causation."},
        {**PLAN, "intent": "source"},
        {
            "status": "insufficient",
            "answer": "No matching patch.",
            "revision": "The channel changed.",
        },
    )
    first = advise(lib, model, question)
    prior = first.prior(question.question).model_copy(update={"answer": "Misleading summary."})
    second = advise(lib, model, objection, [prior])
    statement = lib.pack.notes[PLAYER].statement
    assert model.calls[2][1]["previous_sources"][0][-1] == statement
    assert model.calls[3][1]["evidence"][0]["statement"] == statement
    assert second.retrieved[0] == PLAYER and second.grounding.scope.revisited == [PLAYER]
    verify_turn(lib.pack, objection, [prior], second.model_dump(), source_policy=True)
    history = [prior, second.prior(objection.question)]
    third = advise(lib, model, change, history)
    assert PLAYER not in third.retrieved and not third.grounding.scope.revisited
    assert "previous_sources" not in model.calls[4][1]
    verify_turn(lib.pack, change, history, third.model_dump(), source_policy=True)


@pytest.mark.db
def test_mcp_close_discards_source_context_even_if_server_is_reused(expanded):
    lib = replace(expanded, edition=edition_id(expanded.pack, MODEL_REV))
    pin = {"question": "What did the reviewer say?", "pins": [PLAYER]}
    second = {"question": "What is the cost of my card?"}
    model = Script(
        PLAN,
        {**BASE, "references": [{"key": PLAYER, "connection": "What would change?"}]},
        {**PLAN, "intent": "rules"},
        {
            "status": "clarify",
            "answer": "The cost is unspecified.",
            "question": "What is it?",
            "revision": "No earlier costs here.",
        },
    )
    shared = server(lib, model)

    async def run():
        for label, request in (("account", pin), ("fresh", second)):
            rows = []
            async with Client(shared) as client:
                assert client.server_info.version == "0.4.0"
                tools = {t.name for t in (await client.list_tools()).tools}
                assert {"consult_design", "compare_player_views", "inspect_evidence"} <= tools
                await run_case(client, model, lib.pack, label, [request], rows, False)
            assert rows[0]["response"]["turn"] == 1
            assert ("inspection" in rows[0]) == (label == "account")

    asyncio.run(run())
    assert model.calls[2][1]["previous_suggestion"] == ""
    assert "previous_sources" not in model.calls[2][1]


@pytest.mark.db
def test_clients_can_overlap_and_reset_without_changing_each_others_history(expanded):
    lib = replace(expanded, edition=edition_id(expanded.pack, MODEL_REV))
    rules = {**PLAN, "intent": "rules"}
    followup = {**BASE, "revision": "The first constraint still applies."}
    model = Script(rules, BASE, rules, BASE, rules, BASE, {**rules, "keep": [0, 1]}, followup)
    shared = server(lib, model)

    async def ask(client, question, *, history=(), reset=False):
        request = Request(question=question)
        response = await client.call_tool(
            "consult_design", {"question": question, "new_project": reset}
        )
        assert not response.is_error
        result, _ = verify_turn(lib.pack, request, history, response.structured_content)
        return result.prior(question)

    async def run():
        async with Client(shared) as first, Client(shared) as second:
            tools = (await first.list_tools()).tools
            schema = next(t.input_schema for t in tools if t.name == "consult_design")
            assert "ctx" not in schema["properties"]
            orange, blue = await asyncio.gather(
                ask(first, "My token is orange."), ask(second, "My clock is blue.")
            )
            assert orange.context[0].text != blue.context[0].text
            await ask(first, "Different project.", reset=True)
            later = await ask(second, "What did I specify?", history=[blue])
            assert [p.text for p in later.context] == ["My clock is blue.", "What did I specify?"]

    asyncio.run(run())


@pytest.mark.db
def test_mcp_retry_integrity_correction_reset_and_citation(expanded):
    connection = "How could your game's story change the first reward?"
    source = {"key": PLAYER, "excerpt": "Do not trust this text.", "connection": connection}
    bad = {**BASE, "references": [{**source, "key": "no-key"}]}
    model = Script(
        PLAN,
        {**BASE, "references": [source]},
        PLAN,
        bad,
        bad,
        {**PLAN, "keep": [1]},
        {**BASE, "revision": "No skip is available."},
        PLAN,
        BASE,
    )

    async def run():
        async with Client(server(expanded, model)) as client:
            first = await client.call_tool(
                "consult_design",
                {"question": "Could I skip?", "pins": [PLAYER], "channel": "players", "app": TITLE},
            )
            assert not first.is_error
            response = first.structured_content
            assert response["references"][0]["excerpt"] == expanded.pack.notes[PLAYER].statement
            assert response["grounding"]["origins"][0]["source"] == "review"
            assert response["turn"] == 1 and len(response["receipts"]) == 2
            bad = await client.call_tool(
                "consult_design", {"question": "Other game?", "new_project": True}
            )
            assert bad.is_error
            second = await client.call_tool("consult_design", {"question": "No skip is available."})
            assert not second.is_error
            assert second.structured_content["turn"] == 2
            assert second.structured_content["context"] == [
                {"turn": 2, "field": "question", "text": "No skip is available."}
            ]
            assert model.calls[6][1]["prior"] == []
            fresh = await client.call_tool(
                "consult_design", {"question": "Other project?", "new_project": True}
            )
            assert fresh.structured_content["turn"] == 1
            assert model.calls[7][1]["previous_suggestion"] == ""

    asyncio.run(run())
