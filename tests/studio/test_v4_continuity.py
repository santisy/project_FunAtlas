"""User-owned context survives a missing selection only within the same design session."""

import asyncio
from dataclasses import replace
from types import SimpleNamespace

import pytest
from mcp import Client

from funatlas.studio.continuity import MakerTurn, restore
from funatlas.studio.design_mcp import server
from funatlas.studio.engine import Request
from funatlas.studio.fieldwork import EXPANDED
from funatlas.studio.gaps import missing
from tests.studio.test_v4_dialogue import BASE, PLAN, Script

BRIEF = "Set aside one of four moves for the stop. There is no way to add moves."
CORRECTION = "A warning is impossible. How could the movement rule itself change?"
PLAN_RULES = {**PLAN, "keep": [], "intent": "rules", "searches": []}
FOLLOW = {**BASE, "revision": "Consider only changes to the move itself."}


def turn(brief=BRIEF, question=CORRECTION):
    return MakerTurn(brief=brief, question=question, memory="Extra moves!", answer="Try a popup.")


def test_raw_brief_does_not_become_a_model_summary_or_public_session_field():
    record = turn()
    assert "brief" not in record.model_dump()
    data = {"game": "", "intent": "design", "prior": []}
    request = Request(question="What would a simpler rule be?")
    restore(data, request, [record])
    assert data["game"] == BRIEF
    assert [p["turn"] for p in data["prior"]] == [1, 1]
    assert " ".join(p["text"] for p in data["prior"]) == CORRECTION
    assert record.answer not in str(data) and record.memory not in str(data)


def test_replacement_supersedes_old_brief_and_its_fragments():
    request = Request(question="What is left?", brief="Only six turns this time.")
    data = {
        "game": request.brief,
        "intent": "rules",
        "prior": [{"turn": 1, "field": "brief", "text": BRIEF}],
    }
    restore(data, request, [turn()])
    assert data["game"] == request.brief and not data["prior"]
    history = [
        turn(),
        turn(request.brief, request.question),
        turn("", "I want to compare timings."),
    ]
    other = {"game": "", "intent": "design", "prior": []}
    restore(other, Request(question="What follows?"), history)
    assert other["game"] == request.brief
    assert BRIEF not in str(other)
    assert other["prior"] == [dict(turn=3, field="question", text=history[-1].question)]


def test_no_implicit_brief_for_a_source_search_or_a_new_project():
    request = Request(question="What happened to the bridge in another game?")
    for history, intent in [([turn()], "source"), ([], "design")]:
        data = {"game": "", "intent": intent, "prior": []}
        restore(data, request, history)
        assert data["game"] == "" and not data["prior"]


def test_only_six_recent_literal_lines_are_repeated():
    history = [turn(question=" ".join(f"The player waits for step {i}." for i in range(11)))]
    data = {"game": "", "intent": "rules", "prior": []}
    restore(data, Request(question="Which steps can change?"), history)
    assert len(data["prior"]) == 6
    assert all(p["text"] in history[-1].question for p in data["prior"])
    assert data["prior"][-1]["text"].endswith("10.")


@pytest.mark.db
def test_omitted_brief_in_real_mcp_scope_and_explicit_reset(library):
    pack = replace(library.pack, plan=library.pack.plan.model_copy(update={"pack": EXPANDED}))
    lib = replace(library, pack=pack)
    model = Script(PLAN_RULES, BASE, PLAN_RULES, FOLLOW, PLAN_RULES, FOLLOW, PLAN_RULES, BASE)

    async def check():
        async with Client(server(lib, model)) as client:
            requests = [
                dict(brief=BRIEF, question="Can I wait?"),
                dict(question=CORRECTION),
                dict(question="Would it preserve the timing?"),
                dict(new_project=True, question="What does the next game allow?"),
            ]
            for step, kwargs in enumerate(requests):
                result = await client.call_tool("consult_design", kwargs)
                assert not result.is_error
                reply = result.structured_content
                assert reply["turn"] == [1, 2, 3, 1][step]
                assert not reply["context"]
                assert "brief" not in reply

    asyncio.run(check())
    payloads = [body for stage, body in model.calls if stage == "answer"]
    assert [data["game"] for data in payloads] == [BRIEF, BRIEF, BRIEF, ""]
    assert " ".join(p["text"] for p in payloads[2]["prior"]) == CORRECTION
    assert not payloads[-1]["prior"] and not payloads[-1]["previous_suggestion"]


@pytest.mark.parametrize(
    ("fields", "phrase"),
    [
        (dict(unresolved=["Clock X"]), "Clock X"),
        (dict(apps=[10]), "AppID 10"),
        (dict(apps=[2], catalog_only=["Only a Title"]), "Only a Title"),
        (dict(apps=[1], channels=["announcement"]), "developer announcements for Example"),
        (dict(conflict="The selected game is outside the genre."), "outside the genre"),
    ],
)
def test_empty_response_identifies_only_the_relevant_gap(fields, phrase):
    pack = SimpleNamespace(
        catalog={1: SimpleNamespace(title="Example"), 2: SimpleNamespace(title="Only a Title")}
    )
    scope = {"apps": [], "channels": [], **fields}
    reply = missing(pack, dict(turn=2, scope=scope))
    assert reply.status == "insufficient" and not reply.references
    assert reply.question and reply.revision and phrase in reply.answer
    assert "rate" not in reply.answer
