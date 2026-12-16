"""Release behavior for cases exposed by the original studies, with no model requests."""

import asyncio
import json
from dataclasses import replace

import pytest
from mcp import Client
from pydantic import ValidationError

from funatlas.studio.consultation import DirectPlan, literal_titles
from funatlas.studio.design_dialogue import ResearchPlan, planner_input
from funatlas.studio.design_mcp import server
from funatlas.studio.engine import Request, advise
from funatlas.studio.fieldwork import EXPANDED, expanded_pack
from funatlas.studio.replay_guard import check
from funatlas.studio.replay_limits import RecoveryNote, available
from funatlas.studio.revisions import Project, Submission
from funatlas.studio.service import Library
from scripts.studio.playtest_feedback import nominate
from scripts.studio.v4_feedback import KEY, PUBLIC
from scripts.studio.v4_timing import REPORT, Tape, actual
from tests.studio.test_v4_dialogue import BASE, PLAN, PLAYER, Script


@pytest.fixture(scope="module")
def corpus():
    return expanded_pack()


@pytest.fixture
def serving(library):
    plan = library.pack.plan.model_copy(update={"pack": EXPANDED})
    return replace(library, pack=replace(library.pack, plan=plan))


def attempts():
    return json.loads((PUBLIC.parent / "dialogue/consult/turns.json").read_bytes())


@pytest.mark.parametrize("name", ["fresh", "opening"])
def test_original_invalid_expansions_now_accept_the_direct_query(corpus, name):
    original = attempts()[name][0]
    data, _ = planner_input(Request(**original["request"]), [], corpus)
    for plan in original["failed"]["invalid"]:
        with pytest.raises(ValidationError) as e:
            ResearchPlan.model_validate(plan, context=data)
        assert [(x["loc"], x["type"]) for x in e.value.errors()] == [(("searches",), "too_short")]
        assert DirectPlan.model_validate(plan, context=data).searches == []
        for changes in (
            {"searches": [""]},
            {"searches": None},
            {"searches": ["one"] * 4},
            {"keep": [99]},
        ):
            with pytest.raises(ValidationError):
                DirectPlan.model_validate(plan | changes, context=data)


@pytest.mark.db
def test_original_draw_is_checked_without_retrieving_analogies(serving):
    item = attempts()["opening"][0]
    request = Request(**item["request"])
    model = Script(*item["failed"]["invalid"])
    with pytest.raises(RuntimeError, match="invalid answer"):
        advise(replace(serving, registered_dialogue=True), model, request)
    model = Script(item["failed"]["invalid"][0], BASE)
    answer = advise(serving, model, request)
    assert answer.grounding.status == "rules_only" and not answer.retrieved
    assert (
        answer.calculation.payable_hands == "146"
        and answer.calculation.equally_likely_hands == "252"
    )
    assert [b.stage for b in answer.receipts] == ["understand", "answer"]


@pytest.mark.db
def test_empty_selection_guards_writer_rejection_but_never_provider_failures(serving):
    plan = {**PLAN, "intent": "source", "searches": []}
    request = Request(**attempts()["unknown"][1]["request"])
    model = Script(plan, BASE, BASE)
    answer = advise(serving, model, request)
    assert answer.status == "insufficient" and not answer.references
    assert answer.grounding.status == "no_candidates" and answer.question
    assert len(answer.receipts) == 3 and "92" not in answer.answer
    assert answer.searches == [request.question]
    supply = Script(plan, BASE)

    def fail(stage, body):
        if len(supply.calls) == 2:
            raise RuntimeError("DeepSeek HTTP 429")
        return supply(stage, body)

    with pytest.raises(RuntimeError, match="429"):
        advise(serving, fail, request)
    with pytest.raises(RuntimeError, match="invalid answer"):
        advise(serving, Script(plan, BASE, BASE), Request(question="Which review?", pins=[PLAYER]))


def test_confirm_a_shortened_name_only_from_a_complete_designer_mention(corpus):
    for app, short in [(893050, "BATTLESHIP"), (27400, "Dangerous High School Girls in Trouble!")]:
        title = corpus.catalog[app].title
        assert literal_titles(corpus, [short], "Playing " + title + " now") == [title]
        assert literal_titles(corpus, [short], "Playing " + short + " now") == [short]
    assert literal_titles(corpus, ["Unknown title"], "Playing Slay the Spire") == ["Unknown title"]


def selection(project, evidence=KEY):
    report = json.loads((PUBLIC / "report.json").read_bytes())
    branch = json.loads((PUBLIC / "recovery.json").read_bytes())
    item = nominate(
        project,
        PUBLIC,
        report,
        report["files"],
        evidence,
        branch["step"],
        report["traceHash"],
        branch,
    )
    return item


def test_actual_challenge_uses_the_bound_and_no_model_repair(corpus, tmp_path):
    study = json.loads((PUBLIC / "study.json").read_bytes())
    project = Project(Library(corpus, study["edition"], None, None), "serving-study", tmp_path)
    trial = selection(project)
    assert trial.model_dump(mode="json") == study["recovery"]
    assert not project().shared(KEY)
    shared = project.decide(trial.receipt.id, 1, "attach", share=True)
    assert isinstance(project().shared(KEY)[0], RecoveryNote)
    saved = json.loads(REPORT.read_bytes())
    calls = {x["response"]["input_sha256"]: x for x in saved["responses"]}
    for name, context, draft, window, should_keep in actual(study):
        case = next(r for r in saved["cases"] if r["name"] == name)
        tape = Tape([calls[case["requests"][0]]])
        receipts = []
        result, proof = check(tape, receipts, context, draft, project())
        assert proof.paths[0].observation == trial.observation
        assert "4 legal controls" in trial.observation and window.latest_move == 3
        assert [r.stage for r in receipts] == ["replay_timing"]
        if should_keep:
            assert result == draft and not proof.issue
        else:
            assert proof.issue == "conflicting" and result.status == "clarify"
            assert "move 3" in result.answer and "move 5" not in result.answer
            assert result.experiment is None and not result.references
    project.decide(shared.id, 2, "withdraw")
    assert not available(project(), context["evidence"])


@pytest.mark.db
def test_mcp_only_a_shared_proved_recovery_can_limit_advice(serving, tmp_path):
    project = Project(serving, "proof-study", tmp_path)
    lib = replace(serving, reviews=project)
    turn = selection(project, PLAYER)
    text = turn.observation
    # Even exactly the same text and public hashes cannot grant a recovery.
    claim = Submission(
        evidence=PLAYER,
        category="playtest",
        observation=text,
        report_sha256=turn.report_sha256,
        build="build-" + turn.replay.runtime[:32],
    )
    free = project.submit(claim)
    assert free.id != turn.receipt.id
    project.decide(free.id, 1, "attach", share=True)
    assert not isinstance(project().shared(PLAYER)[0], RecoveryNote)
    model = Script(
        PLAN,
        BASE,
        PLAN,
        BASE,
        dict(
            goal="save_run",
            claim="can_save",
            before_move=5,
            receipt=turn.receipt.id,
            contradicts_replay=False,
        ),
        PLAN,
        BASE,
    )

    async def ask(client):
        reply = await client.call_tool(
            "consult_design",
            dict(
                question="Can a last-turn preview still save the recorded loss?",
                pins=[PLAYER],
                new_project=True,
            ),
        )
        assert not reply.is_error
        return reply.structured_content

    async def run():
        async with Client(server(lib, model)) as client:
            assert "replay" not in await ask(client)
            project.decide(turn.receipt.id, 1, "attach", share=True)
            result = await ask(client)
            assert result["replay"]["issue"] == "too_late"
            assert result["replay"]["paths"] == [
                dict(evidence=PLAYER, receipt=turn.receipt.id, latest_move=3, observation=text)
            ]
            assert "move 3" in result["answer"] and result["status"] == "clarify"
            assert not result["references"]
            project.decide(turn.receipt.id, 2, "withdraw")
            assert "replay" not in await ask(client)

    asyncio.run(run())
    assert [s for s, _ in model.calls].count("replay_timing") == 1
