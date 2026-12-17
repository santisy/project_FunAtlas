"""Exercise decision gates through actual MCP with scripted provider completions."""

import asyncio
from contextlib import nullcontext
from dataclasses import replace

import pytest
from mcp import Client
from pydantic import ValidationError

from funatlas.studio import advisor, design_evidence, engine_policy, gateway
from funatlas.studio.continuity import remember
from funatlas.studio.engine import Request
from funatlas.studio.release import SnapshotLibrary
from funatlas.studio.retrieval import Matches, Ranking
from funatlas.studio.revision_types import ReviewNote, ReviewState
from tests.studio.test_v4_dialogue import PLAN, Script

VERIFIED = advisor.Policy(accounts="verified", design="experiment")
SOURCE = {**PLAN, "intent": "source", "roles": ["players"], "searches": []}
ASK = Request(
    question="Did looking at a route help a player pick a longer path?", channel="players"
)
STORY = "One player checked the lantern and chose the longer path."
PICK = dict(
    fit="direct",
    action="checked the lantern",
    outcome="chose the longer path",
    id=0,
    connection="Which decision should we compare in our own build?",
)
DIRECT = dict(fit="complete", situation=PICK["action"], effect=PICK["outcome"])
RELATED = dict(fit="related", missing="longer path")
BRIEF = "Runners may walk or take the ferry. Only the ferry fare can change. It costs 4 tickets. Each runner starts with 7 tickets."
REQUEST = Request(
    brief=BRIEF, question="Would a lower fare change how often players take the ferry?"
)
EDIT = dict(
    permission="Only the ferry fare can change.",
    lever="ferry price",
    before="4 tickets",
    after="2 tickets",
    literal=False,
    witness="With seven tickets a runner can afford either fare or walk.",
    checks=["7 - 4 >= 0", "7 - 2 >= 0"],
)
FORECAST = dict(
    action="take the ferry",
    alternative="walk",
    eligible="First crossing with seven tickets",
    fixed="Keep route times and starting budget fixed.",
    up="Players conserving tickets can now afford the faster option with less sacrifice.",
    down="A smaller sacrifice might signal a shorter and less satisfying route to explorers.",
    assumption="The prices are visible at the crossing.",
    experience="A lower fare might feel less risky.",
    compare="Assign by player before entry. Take only the first crossing.",
    revert="Revert if uptake does not rise.",
    revision=None,
)


@pytest.fixture(scope="module")
def corpus(pack):
    keys = [k for k, n in pack.notes.items() if pack.sources[n.source].channel == "review"][:14]
    notes = pack.notes.copy()
    for i, k in enumerate(keys):
        notes[k] = notes[k].model_copy(
            update={"statement": STORY if i == 0 else f"Player number {i} crossed a bridge."}
        )
    app = pack.apps[keys[0]]
    return replace(
        pack,
        notes=notes,
        genres={k: "puzzle" if k == app else "arcade" for k in set(pack.apps.values())},
    ), keys


@pytest.fixture
def service(monkeypatch, corpus):
    pack, keys = corpus
    lib = SnapshotLibrary(pack, "4" * 64, None, None, grades={})
    monkeypatch.setattr(SnapshotLibrary, "read", lambda self: nullcontext())

    def rank(conn, library, query, **filters):
        selected = [
            k
            for k in keys
            if k not in filters["excluded"]
            and (not filters["apps"] or pack.apps[k] in filters["apps"])
        ]
        return Ranking(selected, [], Matches({}, {}, False), {})

    monkeypatch.setattr(design_evidence, "rank", rank)
    return lib, keys


def test_exact_live_check_keeps_one_statement_and_matches_inspection(service):
    lib, keys = service
    script = Script(SOURCE, dict(ids=[0, 3, 2]), PICK, DIRECT, DIRECT)
    response = advisor.consult(lib, script, ASK, policy=VERIFIED)
    assert response.grounding.intent == "source" and response.grounding.status == "cited"
    assert (
        response.assessment.selection.fit == "direct"
        and response.assessment.verification == "accepted"
    )
    assert (
        response.assessment.selection.position == 1 and response.assessment.selection.key == keys[0]
    )
    assert response.retrieved == response.assessment.shortlist
    assert response.references[0].excerpt == STORY and response.references[0].key == keys[0]
    assert [k for k, _ in script.calls] == [
        "understand",
        "rerank",
        "read-accounts",
        "corroborate",
        "corroborate",
    ]
    assert (
        script.calls[-1][1] == script.calls[-2][1] == dict(question=ASK.question, statement=STORY)
    )
    assert response.receipts[-1].input_sha256 != response.receipts[-2].input_sha256
    assert response.turn == 1 and not response.format_fallback


@pytest.mark.parametrize(
    ("checks", "verdict"),
    [
        ([RELATED], "missing_link"),
        ([DIRECT, RELATED], "missing_link"),
        ([{}, {}], "unverified"),
        ([DIRECT, {}, {}], "unverified"),
        ([{"fit": "unrelated"}], "unverified"),
        ([{"fit": "related", "missing": "a condition invented by the checker"}], "missing_link"),
    ],
)
def test_support_can_only_decrease_and_never_inject_a_gap(service, checks, verdict):
    lib, _ = service
    script = Script(SOURCE, dict(ids=[0]), PICK, *checks)
    response = advisor.consult(lib, script, ASK, policy=VERIFIED)
    assert response.status == "insufficient" and response.references[0].excerpt == STORY
    assert response.assessment.verification == verdict
    assert response.assessment.selection.fit == "partial"
    assert "a condition invented" not in response.model_dump_json()
    assert len(script.calls) == len(checks) + 3


def test_generated_partial_cannot_be_promoted_or_presuppose_an_event(service):
    lib, _ = service
    partial = dict(
        fit="partial",
        id=0,
        gap="whether the invented scenario recurred",
        connection=PICK["connection"],
    )
    result = advisor.consult(
        lib, Script(SOURCE, dict(ids=[0]), partial, DIRECT), ASK, policy=VERIFIED
    )
    assert result.status == "insufficient" and "invented" not in result.model_dump_json()
    assert result.assessment.selection.fit == "partial"


@pytest.mark.parametrize("reason", ["length", "content_filter"])
def test_only_output_limits_can_downgrade_and_all_receipts_remain_visible(service, reason):
    lib, _ = service
    script = Script(SOURCE, dict(ids=[0]), PICK, DIRECT, DIRECT)

    def bounded(stage, body):
        reply = script(stage, body)
        if body["thinking"]["type"] == "enabled":
            assert "temperature" not in body
            return reply.model_copy(update=dict(finish=reason, content="incomplete and unusable"))
        return reply

    if reason != "length":
        with pytest.raises(RuntimeError, match="did not complete"):
            advisor.consult(lib, bounded, ASK, policy=VERIFIED)
    else:
        answer = advisor.consult(lib, bounded, ASK, policy=VERIFIED)
        assert answer.status == "insufficient" and answer.format_fallback
        assert answer.receipts[-1].stage == "corroborate-limit" and len(answer.receipts) == 5
        assert "incomplete and unusable" not in answer.model_dump_json()


def test_bad_input_digest_or_failure_never_becomes_advice(service):
    lib, _ = service
    for issue in ("digest", "network"):
        script = Script(SOURCE, dict(ids=[0]), PICK, DIRECT, DIRECT)

        def failure(stage, body, issue=issue, script=script):
            reply = script(stage, body)
            if len(script.calls) < 5:
                return reply
            if issue == "network":
                raise RuntimeError("network")
            return reply.model_copy(update={"input_sha256": "0" * 64})

        with pytest.raises(RuntimeError, match=r"receipt|network"):
            advisor.consult(lib, failure, ASK, policy=VERIFIED)
        assert len(script.calls) == 5


def test_conflicting_pin_or_project_exclusion_rejected_before_dispatch(service):
    lib, keys = service
    script = Script()
    restricted = replace(lib, reviews=lambda: ReviewState(excluded=keys[:1]))
    for fields in [
        dict(pins=keys[:1]),
        dict(pins=keys[1:2], channel="store"),
        dict(pins=["missing"]),
        dict(pins=[keys[1]] * 2),
    ]:
        with pytest.raises(ValueError):
            advisor.consult(restricted, script, ASK.model_copy(update=fields), policy=VERIFIED)
    assert not script.calls
    result = advisor.consult(restricted, Script(SOURCE, dict(ids=[])), ASK, policy=VERIFIED)
    assert keys[0] not in result.assessment.candidates and not result.references


def test_pins_and_approved_notes_stay_on_scoped_reader(service):
    lib, keys = service
    project = ReviewState(
        revision="revision-one",
        notes={
            keys[0]: [
                ReviewNote(id="private", text="never share my note"),
                ReviewNote(id="feedback", text="one test", share_with_model=True),
            ]
        },
    )
    scoped = replace(lib, reviews=lambda: project)
    script = Script(
        SOURCE,
        dict(
            status="explanation",
            answer="One player chose the longer path.",
            references=[dict(key=keys[0], connection=PICK["connection"])],
        ),
    )
    answer = advisor.consult(
        scoped, script, ASK.model_copy(update=dict(pins=keys[:1])), policy=VERIFIED
    )
    assert answer.assessment is None and answer.references[0].excerpt == STORY
    assert answer.grounding.project.revision == "revision-one"
    assert "one test" in str(script.calls) and "never share" not in str(script.calls)
    assert "never share" not in answer.model_dump_json()


def test_design_generation_cannot_read_foreign_rules_and_keeps_optional_links(service):
    lib, keys = service
    script = Script(PLAN, EDIT, EDIT, FORECAST)
    answer = advisor.consult(lib, script, REQUEST, policy=VERIFIED)
    assert answer.status == "proposal" and answer.proposal_policy == "experiment"
    assert not answer.retrieved and not answer.references and not answer.grounding.origins
    assert (
        answer.inspect_comparisons.edition == lib.edition
        and len(answer.inspect_comparisons.keys) == 3
    )
    assert set(answer.inspect_comparisons.keys) <= set(keys)
    assert [s for s, _ in script.calls] == ["understand", "draft-edit", "check-edit", "forecast"]
    assert all(STORY not in str(data) and "evidence" not in data for _, data in script.calls[1:])
    assert "witness" not in script.calls[2][1]["draft"]
    assert script.calls[3][1]["edit"] == EDIT
    assert answer.mechanism.rule == answer.experiment.change
    assert "7 - 2" in answer.answer
    assert "first crossing" in answer.experiment.observe.lower()


def test_new_brief_overrides_and_earlier_proposals_never_authorize_the_change(service):
    lib, _ = service
    first = advisor.consult(lib, Script(PLAN, EDIT, EDIT, FORECAST), REQUEST, policy=VERIFIED)
    old = remember(REQUEST, first)
    observed = "A player was unsure of the cost."
    change = REQUEST.model_copy(
        update={
            "question": "Now the fare must be 3 tickets. What changes?",
            "observation": observed,
            "brief": "",
        }
    )
    next_edit = EDIT | dict(after="3 tickets", checks=["7 - 3 >= 0"])
    script = Script(
        PLAN,
        next_edit,
        next_edit,
        FORECAST | dict(revision="Three replaces two after the correction."),
    )
    second = advisor.consult(lib, script, change, [old], policy=VERIFIED)
    assert second.turn == 2 and second.revision and "3 tickets" in second.experiment.change
    assert script.calls[1][1]["game"] == BRIEF and script.calls[1][1]["playtest"] == observed
    assert script.calls[1][1]["previous_suggestion"].startswith(first.mechanism.rule)
    bad = EDIT | dict(permission=old.answer[:25])
    fail = advisor.consult(lib, Script(PLAN, bad, bad, bad), change, [old], policy=VERIFIED)
    assert fail.status == "insufficient" and fail.format_fallback and not fail.experiment
    replace_brief = change.model_copy(update={"brief": BRIEF.replace("7 tickets", "9 tickets")})
    script = Script(PLAN, next_edit, next_edit, FORECAST | dict(revision="The budget changes."))
    advisor.consult(lib, script, replace_brief, [old], policy=VERIFIED)
    assert script.calls[1][1]["game"] == replace_brief.brief


def test_inspection_and_reset_are_isolated_in_actual_tool_sessions(service):
    lib, _ = service
    script = Script(
        PLAN,
        EDIT,
        EDIT,
        FORECAST,
        {},
        {},
        {},
        {},
        PLAN,
        EDIT,
        EDIT,
        FORECAST | dict(revision="The same action is still eligible."),
        SOURCE,
        dict(ids=[]),
        SOURCE,
        dict(ids=[]),
    )
    server = gateway.server(lib, script, policy=VERIFIED)

    async def run():
        async with Client(server) as client:
            status = (await client.call_tool("dataset_status", {})).structured_content
            assert status["consultation"] == VERIFIED.model_dump()
            first = (
                await client.call_tool("consult_design", REQUEST.model_dump(exclude_none=True))
            ).structured_content
            assert first["turn"] == 1
            records = await client.call_tool("inspect_evidence", first["inspect_comparisons"])
            assert not records.is_error and len(records.structured_content["records"]) == 3
            bad = await client.call_tool(
                "consult_design", {"question": "Change the rules?", "new_project": True}
            )
            assert bad.is_error and "No turn was saved" in bad.content[0].text
            second = await client.call_tool("consult_design", dict(question="Keep the same fare?"))
            assert second.structured_content["turn"] == 2
            assert script.calls[9][1]["game"] == BRIEF
            restart = await client.call_tool(
                "consult_design", dict(question=ASK.question, channel="players", new_project=True)
            )
            assert restart.structured_content["turn"] == 1
        async with Client(server) as client:
            clean = await client.call_tool(
                "consult_design", dict(question=ASK.question, channel="players")
            )
            assert clean.structured_content["turn"] == 1 and BRIEF not in str(script.calls[-2:])

    asyncio.run(run())


def test_operator_policy_is_not_a_maker_parameter(monkeypatch):
    for key, expected in engine_policy.PROFILES.items():
        monkeypatch.setenv("FUNATLAS_ENGINE", key)
        assert engine_policy.configured() == expected
    monkeypatch.setenv("FUNATLAS_ENGINE", "different")
    with pytest.raises(ValueError, match="FUNATLAS_ENGINE"):
        engine_policy.configured()
    with pytest.raises(ValidationError):
        Request(question="Why?", policy="classic")
    with pytest.raises(ValidationError):
        advisor.Policy(accounts="custom")


@pytest.mark.parametrize("profile", engine_policy.PROFILES)
@pytest.mark.parametrize("available", [False, True])
def test_mcp_reports_experimental_profiles_and_local_first_path(service, profile, available):
    lib, _ = service
    policy = engine_policy.PROFILES[profile]
    app = gateway.server(lib, Script() if available else None, policy=policy)

    async def run():
        async with Client(app) as client:
            reply = (await client.call_tool("dataset_status", {})).structured_content
            instructions = client.instructions
            assert "find_examples" in instructions and "inspect_evidence" in instructions
            assert "A rank is not a confidence estimate" in instructions
            if available:
                assert instructions.index("find_examples") < instructions.index("consult_design")
                assert "DeepSeek Flash" in instructions
            else:
                assert "Live consultation is off" in instructions
            assert reply["consultation"] == policy.model_dump()
            for text in (reply["guidance"], instructions):
                assert ("experimental consultation" in text) == profile.startswith("study-")

    asyncio.run(run())


def test_default_hides_uncited_player_claim_even_in_negative_language(service):
    lib, _ = service
    draft = dict(
        status="insufficient",
        answer="An unverified reviewer counted eighty flights.",
        question="Why did eighty flights end the trial?",
        references=[],
    )
    script = Script(SOURCE, draft, dict(query=None, channel=None))
    result = advisor.consult(lib, script, ASK)
    assert result.status == "insufficient" and result.citation_check.state == "no_citation"
    assert result.citation_check.inspect_evidence.keys == result.retrieved[:8]
    assert result.receipts and len(script.calls) == len(result.receipts)
    assert not result.references and "eighty" not in result.model_dump_json()
    assert "eighty" not in remember(ASK, result).model_dump_json()
    assert result.source_review.outcome == "no_search"


def test_inspection_asserts_only_authenticity(service):
    from funatlas.studio.source_boundary import enforce

    lib, keys = service
    answer = "One player took the longer path."
    refs = [dict(key=keys[0], connection=PICK["connection"], excerpt="A generated misquotation.")]
    result = advisor.consult(
        lib, Script(SOURCE, dict(status="explanation", answer=answer, references=refs)), ASK
    )
    assert result.status == "explanation" and result.answer == answer
    assert result.citation_check.state == "attached"
    assert result.citation_check.inspect_evidence.keys == [keys[0]]
    assert "model interpretation" in result.citation_check.guidance
    assert result.references[0].excerpt == STORY

    def invalid(**changes):
        with pytest.raises(ValueError):
            enforce(lib.pack, result.model_copy(update=changes))

    invalid(references=[])
    invalid(sources=[])
    invalid(references=result.references * 2)
    invalid(retrieved=[])
    invalid(grounding=result.grounding.model_copy(update={"supplied": {}}))
    invalid(references=[result.references[0].model_copy(update={"excerpt": "A misquotation"})])
    invalid(sources=[result.sources[0].model_copy(update={"statement": "Different note."})])


def test_incorrect_offer_is_never_rescued_by_an_indirect_citation(service):
    lib, keys = service
    answer = dict(
        status="explanation",
        answer="One account confirms the claim.",
        references=[dict(key=keys[-1], connection=PICK["connection"])],
    )
    with pytest.raises(RuntimeError, match="invalid answer"):
        advisor.consult(
            lib,
            Script(SOURCE, dict(ids=[0]), answer, answer),
            ASK,
            policy=advisor.Policy(accounts="passages"),
        )


@pytest.mark.parametrize(
    "invalid",
    [
        dict(status="proposal"),
        dict(revision="Not a followup"),
        dict(
            references=[
                dict(key=0, connection=PICK["connection"]),
                dict(key=1, connection=PICK["connection"]),
            ]
        ),
    ],
)
def test_passages_reads_only_its_shortlist_and_repairs_wrong_answer_shape(service, invalid):
    lib, keys = service
    good = dict(
        status="explanation",
        answer="The player chose the longer path.",
        references=[dict(key=keys[0], connection=PICK["connection"])],
    )
    attempt = good | invalid
    if "references" in invalid:
        attempt["references"] = [{**r, "key": keys[r["key"]]} for r in invalid["references"]]
    script = Script(SOURCE, dict(ids=[0, 1]), attempt, good)
    result = advisor.consult(lib, script, ASK, policy=advisor.Policy(accounts="passages"))
    assert len(result.assessment.candidates) > 6 and len(result.retrieved) == 2
    assert result.citation_check.state == "attached" and result.references[0].excerpt == STORY
    assert (
        result.assessment.shortlist == result.retrieved
        and result.assessment.method == "passages_text"
    )
    assert len(script.calls) == 4 and len(script.calls[-1][1]["evidence"]) == 2
    assert not any("rank" in v for v in script.calls[-1][1]["evidence"])


def test_reader_can_return_no_candidates_on_a_scoped_search(service):
    lib, _ = service
    result = advisor.consult(
        lib, Script(SOURCE, dict(ids=[])), ASK, policy=advisor.Policy(accounts="passages")
    )
    assert result.status == "insufficient" and not result.retrieved
    assert result.assessment.candidates and not result.assessment.shortlist
    assert (
        result.citation_check.state == "empty_selection"
        and result.citation_check.inspect_evidence is None
    )
    assert "this search" in result.answer


@pytest.mark.parametrize("inferred", ["design", "rules", "source"])
def test_evidence_request_overrides_inferred_intent_before_search(service, inferred):
    from funatlas.studio.planned_evidence import prepare

    lib, keys = service
    fake = Script({**PLAN, "intent": inferred, "memory": "A suggestion made up by a planner."})
    request = ASK.model_copy(update={"pins": [keys[-1]]})
    result = prepare(lib, fake, request)
    assert [k for k, _ in fake.calls] == ["understand"]
    assert result.grounding.intent == "source" and result.planner_intent == inferred
    assert not result.grounding.origins and result.grounding.status == "uncited"
    assert 0 < len(result.records) <= 8
    selected = [r.key for r in result.records]
    assert keys[-1] in selected and result.inspect_evidence.keys == selected
    assert all(r.statement == lib.pack.notes[r.key].statement for r in result.records)
    assert "suggestion made up" not in result.model_dump_json()
    assert not {"answer", "revision", "experiment", "references", "memory"} & set(
        result.model_dump()
    )


def test_planning_cannot_dispatch_for_an_excluded_pin_or_broaden_an_empty_scope(service):
    from funatlas.studio.planned_evidence import prepare

    lib, keys = service
    blocked = replace(lib, reviews=lambda: ReviewState(excluded=keys))
    fake = Script(PLAN)
    with pytest.raises(ValueError):
        prepare(blocked, fake, ASK.model_copy(update={"pins": keys[:1]}))
    assert not fake.calls
    empty = prepare(blocked, fake, ASK)
    assert empty.records == [] and empty.inspect_evidence is None
    assert "current search" in empty.guidance
    assert empty.grounding.scope.channels == ["discussion", "review"]
    assert len(fake.calls) == 1


def test_mcp_planner_is_private_by_default_and_does_not_commit_a_turn(service):
    lib, keys = service
    script = Script(
        SOURCE,
        dict(
            status="explanation",
            answer="One player took the longer path.",
            references=[dict(key=keys[0], connection=PICK["connection"])],
        ),
        PLAN,
        SOURCE,
        PLAN,
    )

    async def run():
        async with Client(gateway.server(lib, None)) as local:
            assert "prepare_evidence" not in {t.name for t in (await local.list_tools()).tools}
        async with Client(gateway.server(lib, script)) as client:
            tools = {t.name: t for t in (await client.list_tools()).tools}
            assert tools["prepare_evidence"].annotations.open_world_hint
            assert not tools["prepare_evidence"].annotations.read_only_hint
            args = ASK.model_dump(exclude_none=True)
            for fields in ({"policy": "classic"}, {"new_project": "yes"}, {"history": []}):
                failed = await client.call_tool("consult_design", {**args, **fields})
                assert failed.is_error
            assert not script.calls
            first = await client.call_tool("consult_design", args)
            assert first.structured_content["turn"] == 1
            other = {"question": "What else did another player report?", "channel": "players"}
            for extra in (
                {"use_session": "yes"},
                {"use_session": 1},
                {"history": []},
                {"request": dict(other, intent="design")},
            ):
                bad = await client.call_tool("prepare_evidence", {"request": other, **extra})
                assert bad.is_error, extra
            assert len(script.calls) == 2
            for options, n in (({}, 0), ({"use_session": True}, 1), ({}, 0)):
                got = await client.call_tool("prepare_evidence", {"request": other, **options})
                data = got.structured_content
                assert not got.is_error and data["history_turns"] == n
                info = script.calls[-1][1]
                assert info["turn"] == n + 1 and bool(info.get("previous_sources")) == bool(n)
                assert bool(info["previous_suggestion"]) == bool(n)
                checked = await client.call_tool("inspect_evidence", data["inspect_evidence"])
                assert checked.structured_content["records"] == data["records"]
            assert [stage for stage, _ in script.calls] == [
                "understand",
                "answer",
                *["understand"] * 3,
            ]

    asyncio.run(run())


@pytest.mark.parametrize(
    "version,questions", [("--v04", ["Where?"]), ("--v05", ["Where?", "When?"])]
)
def test_planning_cli_rejects_unsupported_modes_before_opening_a_model(
    monkeypatch, version, questions
):
    from funatlas.studio import cli

    monkeypatch.setattr(
        "sys.argv", ["funatlas", version, "chat", "--live", "--evidence-only", *questions]
    )
    monkeypatch.setattr(cli, "Flash", lambda: pytest.fail("No model required"))
    with pytest.raises(SystemExit) as exc:
        cli.main()
    assert exc.value.code == 2


def test_only_planning_from_cli_uses_the_same_source_policy(service, monkeypatch, capsys):
    import json

    from funatlas.studio import cli, revisions

    lib, _ = service
    script = Script(PLAN)
    monkeypatch.setattr(
        "sys.argv",
        [
            "funatlas",
            "--v05",
            "chat",
            "--live",
            "--channel",
            "players",
            "--evidence-only",
            ASK.question,
        ],
    )
    monkeypatch.setattr(cli, "open_snapshot", lambda _: nullcontext(lib))
    monkeypatch.setattr(revisions, "enable", lambda current: current)
    monkeypatch.setattr(cli, "Flash", lambda: nullcontext(object()))
    monkeypatch.setattr(cli, "DesignModel", lambda _: script)
    cli.main()
    data = json.loads(capsys.readouterr().out)
    assert [stage for stage, _ in script.calls] == ["understand"]
    assert data["planner_intent"] == "design" and data["grounding"]["intent"] == "source"
    assert "answer" not in data and data["records"] and data["inspect_evidence"]
