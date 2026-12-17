"""The maker supplies the idea. The service checks the change and returns scoped references."""

import asyncio
from dataclasses import replace

import pytest
from mcp import Client
from pydantic import ValidationError

from funatlas.studio import design_challenge as review
from funatlas.studio import gateway
from funatlas.studio.evidence_search import Finder
from funatlas.studio.revision_types import ReviewState
from tests.studio import test_evidence_brief as samples

setup = samples.setup
dataset = samples.dataset
DRAFT = dict(
    proposal="Show the price beside one upgrade.", test="Compare first purchases after a break."
)
CRITIQUE = dict(
    rule="All purchases are voluntary.",
    prediction="Players may compare prices before spending.",
    risk="A suggested first purchase may crowd out experimentation.",
    check="Watch for more varied first purchases.",
    behavior_query="I bought the same upgrade after every break",
    risk_query="Following the first suggestion felt compulsory",
)
REQUEST = review.Review(**samples.REQUEST, draft=DRAFT, critique=CRITIQUE)


def revision(panel, **kwargs):
    obj = dict(
        identity=panel.identity,
        action="keep",
        final=DRAFT,
        rationale="No new constraint changes the proposed trial.",
    )
    return review.Revision(**{**obj, **kwargs})


def test_preserve_without_importing_a_project_fact(setup):
    finder, _ = setup
    first, _, _ = review.gather(finder, REQUEST)
    views = first.evidence.observations
    assert len(views) == len({r.document for r in views}) == 8
    assert set(first.behavior + first.risk) == {r.key for r in views}
    assert all(r.genre == REQUEST.genre for r in views)
    assert not any(r.selected for r in views)
    assert not first.evidence.receipts and first.evidence.discussion is None
    decision = review.resolve(finder, REQUEST, revision(first))
    assert decision.before == decision.result.final == REQUEST.draft
    assert decision.parent == first.identity and not decision.references.observations
    assert decision.rule == REQUEST.critique.rule


@pytest.mark.parametrize("k,v", [("draft", dict(**DRAFT)), ("critique", dict(**CRITIQUE))])
def test_changing_the_question_even_with_identical_hits_invalidates_choice(setup, k, v):
    finder, _ = setup
    panel, _, _ = review.gather(finder, REQUEST)
    v = (
        {**v, "test": "Count speed only."}
        if k == "draft"
        else {**v, "risk": "This may conceal price."}
    )
    request = review.Review(**{**REQUEST.model_dump(), k: v})
    with pytest.raises(ValueError, match="changed"):
        review.resolve(finder, request, revision(panel))


def test_reject_changed_action_outside_reports_and_project_revision(setup):
    finder, _ = setup
    panel, _, _ = review.gather(finder, REQUEST)
    key = panel.evidence.observations[0].key
    with pytest.raises(ValueError, match="Decision"):
        review.resolve(finder, REQUEST, revision(panel, action="revise"))
    with pytest.raises(ValidationError):
        revision(panel, evidence=[key])
    with pytest.raises(ValidationError):
        revision(panel, evidence=[key, key], connection="Same source")
    with pytest.raises(ValidationError):
        revision(panel, connection="Evidence with no reference")
    state = ReviewState(revision="changed", excluded=[key])
    other = Finder(replace(finder.lib, reviews=lambda: state), finder.matrix)
    fresh, _, _ = review.gather(other, REQUEST)
    assert key not in {r.key for r in fresh.evidence.observations}
    with pytest.raises(ValueError, match="changed"):
        review.resolve(other, REQUEST, revision(panel))
    with pytest.raises(ValueError, match="outside"):
        review.resolve(other, REQUEST, revision(fresh, evidence=[key], connection="Changed source"))


def test_keep_allowed_when_there_are_no_observations(setup):
    finder, _ = setup
    state = ReviewState(excluded=list(finder.lib.pack.notes))
    hidden = Finder(replace(finder.lib, reviews=lambda: state), finder.matrix)
    panel, _, _ = review.gather(hidden, REQUEST)
    assert not panel.evidence.observations and not panel.behavior and not panel.risk
    assert review.resolve(hidden, REQUEST, revision(panel)).result.action == "keep"


def test_untrusted_request_and_linked_change_over_mcp(setup):
    finder, _ = setup
    server = gateway.server(finder.lib, None)
    review.register(server, finder)

    async def run():
        async with Client(server) as client:
            req = REQUEST.model_dump()
            for bad in (
                dict(request=req, edit=True),
                dict(request={**req, "permit_write": True}),
                dict(
                    request={
                        **req,
                        "critique": {**CRITIQUE, "risk_query": CRITIQUE["behavior_query"].upper()},
                    }
                ),
            ):
                response = await client.call_tool("challenge_design", bad)
                assert response.is_error
            reply = await client.call_tool("challenge_design", dict(request=req))
            assert not reply.is_error
            info = reply.structured_content
            key = info["evidence"]["observations"][1]["key"]
            rev = dict(
                identity=info["identity"],
                action="change_test",
                final={**DRAFT, "test": "Count alternative first choices."},
                rationale="A purchase count alone misses which option players picked.",
                evidence=[key],
                connection="One purchase raises the possibility of a narrow default.",
            )
            out = await client.call_tool("resolve_design_review", dict(request=req, revision=rev))
            assert not out.is_error
            assert out.structured_content["result"] == rev
            assert [o["key"] for o in out.structured_content["references"]["observations"]] == [key]
            again = await client.call_tool(
                "resolve_design_review", dict(request=req, revision={**rev, "action": "revise"})
            )
            assert again.is_error

    asyncio.run(run())
