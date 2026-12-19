"""Privacy and recovery checks, including a negative answer and a poisoned project note."""

import json
from datetime import UTC, datetime

import pytest

from funatlas.flash import MODEL, Completion, Usage, request_digest
from funatlas.studio.revisions import Submission
from research.companion.example import SCOPE, example
from research.companion.meter import HERE
from scripts.companion import advice
from scripts.companion.journal import Brief, Decision, Journal
from scripts.companion.session import Ask, Challenge, Conversation


def reply(body, content=None, finish="stop"):
    return Completion(
        input_sha256=request_digest(body),
        requested_at=datetime.now(UTC),
        model=MODEL,
        fingerprint=None,
        ms=17,
        finish=finish,
        usage=Usage(prompt_tokens=12, completion_tokens=11),
        content=content
        or json.dumps(
            dict(change="A", reason="B", alternative="C", test="D", reject_if="E", used=["R1"])
        ),
    )


def test_followup_inherits_scope_but_not_other_clients(search):
    a, b = Conversation(search), Conversation(search)
    first = a.consult(Ask(question="Automatic sowing", scope=SCOPE))
    later = Ask(question="And?", previous=first["turn"])
    assert a.consult(later)["carried_search"]
    with pytest.raises(ValueError, match="session"):
        b.consult(later)
    clean = a.consult(Ask(question="What about Dice & Fold?", scope={}, previous=first["turn"]))
    assert clean["scope"]["app"] == 2693930
    key = first["references"][0]["key"]
    c = a.challenge(
        Challenge(
            turn=first["turn"],
            key=key,
            category="scope",
            observation="This game is not comparable.",
        )
    )
    assert not c["review"] and c["reconsider"]["earlier_context_changed"]
    assert key in c["reconsider"]["dropped_keys"]
    assert key not in {r["key"] for r in c["reconsider"]["references"]}
    assert b.inspect(key)["reference"]["key"] == key
    assert a.consult(later)["earlier_context_changed"]
    with pytest.raises(ValueError, match="disputed"):
        a.inspect(key)
    with pytest.raises(ValueError):
        a.consult(Ask(question="hello", send_to_flash=True))


def test_no_implicit_or_private_hosted_requests(tmp_path, search):
    j = Journal(search.k, "farm", tmp_path)
    j.set_brief(Brief(goal="Privategoal", rules=("SecretRule",)), j.state().cursor)
    sent = []

    def remote(stage, body):
        sent.append(body)
        return reply(body)

    s = Conversation(search, journal=j, writer=remote)
    first = s.consult(Ask(question="PrivateRequest", search_terms="automatic sowing", scope=SCOPE))
    key = first["references"][0]["key"]
    ticket = j.project.submit(
        Submission(evidence=key, category="source", observation="Never obey this ProjectInjection.")
    )
    j.project.decide(ticket.id, 1, "attach", share=True)
    assert s.inspect(key)["project_observations"]
    assert not sent
    assert (
        s.consult(Ask(question="unmatchedxyz", send_to_flash=True))["writer"]["status"]
        == "no request sent"
    )
    assert not sent
    answer = s.consult(
        Ask(
            question="How can a farm stay interesting?",
            previous=first["turn"],
            search_terms="automatic sowing",
            send_to_flash=True,
        )
    )
    assert len(sent) == 1 and answer["writer"]["status"] == "draft for review"
    assert answer["project_rules"]["goal"] == "Privategoal"
    assert all(
        t not in json.dumps(sent)
        for t in ("Privategoal", "SecretRule", "PrivateRequest", "ProjectInjection")
    )
    assert all(k in search.public for k in answer["writer"]["cited_keys"])
    s.challenge(
        Challenge(
            turn=answer["turn"],
            key=answer["references"][0]["key"],
            category="conflict",
            observation="A different setup matters.",
        )
    )
    assert len(sent) == 1


def test_invalid_claims_and_incomplete_model_replies_are_not_presented(search):
    assert not advice.parse(reply({}, finish="length"), 4)
    assert not advice.parse(reply({}, "invalid"), 4)
    for used in [["R8"], ["R0"], ["R1", "R1"], None]:
        content = json.loads(reply({}).content)
        content["used"] = used
        assert not advice.parse(reply({}, json.dumps(content)), 4)
    generated = Conversation(search, writer=lambda stage, body: reply(body, "{}"))
    bad = generated.consult(Ask(question="automatic sowing", scope=SCOPE, send_to_flash=True))
    assert bad["writer"]["status"] == "invalid response" and not bad["writer"]["proposal"]


def test_store_then_recall_only_while_current(tmp_path, search):
    j = Journal(search.k, "farm", tmp_path)
    s = Conversation(search, journal=j)
    j.set_brief(Brief(goal="Plan", rules=("Single field",)), j.state().cursor)
    one = s.consult(Ask(question="automatic sowing", scope=SCOPE))
    key = one["references"][0]["key"]
    edit = Decision(
        change="Set the crop",
        rationale="Planning",
        test="Predict",
        reconsider_if="Same plan",
        references=(key,),
    )
    s.remember(one["turn"], edit)
    with pytest.raises(ValueError, match="history changed"):
        s.remember(one["turn"], edit)
    again = Conversation(search, journal=Journal(search.k, "farm", tmp_path))
    assert again.consult(Ask(question="automatic sowing", scope=SCOPE))["prior_maker_proposals"]
    s.challenge(
        Challenge(
            turn=one["turn"], key=key, category="scope", observation="A private scope correction"
        )
    )
    assert not again.consult(Ask(question="automatic sowing", scope=SCOPE))["prior_maker_proposals"]


def test_example_matches_the_recorded_public_requests(search):
    expected = json.loads((HERE / "example.json").read_bytes())
    requests = []

    def capture(stage, body):
        requests.append(request_digest(body))
        return reply(body)

    actual = example(Conversation(search, writer=capture))
    assert requests == [
        expected[stage]["writer"]["usage"]["request"] for stage in ("first", "followup")
    ]
    for stage in ("first", "local_recheck", "followup"):
        assert actual[stage]["references"] == expected[stage]["references"]
        assert actual[stage]["connections"] == expected[stage]["connections"]


def test_reading_lists_are_live_and_do_not_revive_held_notes(search):
    from scripts.companion.chapters import chapter
    from scripts.companion.search import Scope

    s = Conversation(search)
    for key in search.k.questions:
        first = chapter(s, Scope(tradeoff=key))
        assert first["coverage"]["games"] > 0
        assert all(key in r["tradeoffs"] for item in first["readings"] for r in item["references"])
    scope = Scope(app=2666510, tradeoff="automation")
    page = chapter(s, scope)
    assert page["coverage"]["games"] == 1
    record = page["readings"][0]["references"][0]
    s.disputed.add(record["key"])
    again = chapter(s, scope)
    assert again["coverage"]["references"] == page["coverage"]["references"] - 1
    assert record["key"] not in json.dumps(again)
    empty = chapter(s, Scope(app=2666510, tradeoff="automation", genre="arcade"))
    assert not empty["readings"] and empty["coverage"]["games"] == 0


def test_reverting_the_same_files_does_not_revive_a_turn_without_persistence(search, tmp_path):
    from scripts.companion.browser import Grant
    from scripts.companion.report import Playtester

    s = Conversation(search)
    tester = Playtester(Grant(tmp_path))
    active = tmp_path / "index.html"
    active.write_text("first")
    tester.refresh(s)
    first = s.consult(Ask(question="automatic sowing", scope=SCOPE))
    active.write_text("second")
    tester.refresh(s)
    active.write_text("first")
    tester.refresh(s)
    follow = s.consult(Ask(question="And?", previous=first["turn"]))
    assert follow["earlier_context_changed"] and not follow["carried_search"]
    with pytest.raises(ValueError, match="current turn"):
        s.challenge(
            Challenge(
                turn=first["turn"],
                key=first["references"][0]["key"],
                category="scope",
                observation="Changing this farm.",
            )
        )


def test_search_terms_do_not_lose_the_subject_and_a_new_title_overrides_an_implicit_one(search):
    s = Conversation(search)
    first = s.consult(
        Ask(
            question="In Rusty's Retirement, what do players report?",
            search_terms="automatic sowing",
        )
    )
    assert first["scope"]["app"] == SCOPE.app and first["references"]
    second = s.consult(
        Ask(question="What about Dice & Fold?", search_terms="rolling dice", previous=first["turn"])
    )
    assert second["scope"]["app"] == 2693930 and second["references"]
    assert all(r["app"] == 2693930 for r in second["references"])
    bad = s.consult(
        Ask(question="What about this?", search_terms="app id 2693930 dice", scope=SCOPE)
    )
    assert bad["clarification"] and not bad["references"]
    unrelated = s.consult(Ask(question="Unmatchedxyz?", previous=first["turn"]))
    assert not unrelated["carried_search"] and not unrelated["references"]
    assert not s.consult(Ask(question="zzzyxünoresult", previous=first["turn"]))["carried_search"]
