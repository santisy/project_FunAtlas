"""Private project context, source eligibility and dependency propagation over actual MCP."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Barrier

import pytest
from mcp import Client
from pydantic import ValidationError

from funatlas.studio.evidence_search import Finder
from funatlas.studio.investigation_mcp import server
from funatlas.studio.project_mcp import Notes
from funatlas.studio.project_notes import Project, Update
from funatlas.studio.project_state import ChangeError
from funatlas.studio.revision_types import ReviewNote, ReviewState
from tests.studio import test_evidence_brief as source

dataset = source.dataset
setup = source.setup
A = Project(project="river", build="trial")
B = Project(project="river", build="final")
C = Project(project="kitchen", build="trial")
COST = dict(name="cost", kind="rule", text="A move costs a drop.")
LIMIT = dict(name="limit", kind="rule", text="Four turns.")
FEEDBACK = dict(
    name="pause", kind="feedback", origin="simulation", text="The route paused before a move."
)
DRAFT = dict(
    kind="proposal",
    name="edit",
    edit="Preview the drop.",
    prediction="Fewer rejected attempts.",
    risk="It might obscure the exit.",
    test="Compare exits and rejections.",
    requires=["cost", "pause"],
)
RELATED = dict(DRAFT, name="follow", requires=["edit"])
OTHER = dict(DRAFT, name="keep", requires=["limit"], rules="named")
DISPUTE = dict(name="pause", kind="challenge", reason="The pause came from the capture script.")
RETRACT = dict(name="pause", kind="withdraw", reason="The event was an artifact.")


def step(notes, finder, *actions, scope=A, previous=None):
    return notes.open(
        finder, scope, Update.model_validate(dict(scope=scope, actions=actions, previous=previous))
    )


def test_transitive_review_and_no_cross_scope_reuse(setup):
    finder, _ = setup
    n = Notes()
    d = step(n, finder, COST, LIMIT, FEEDBACK, DRAFT, RELATED, OTHER)
    assert not d.pending and len(d.proposals) == 3
    assert n.open(finder, B).head is None and not n.open(finder, C).rules
    d.proposals[0].requires.clear()
    assert n.open(finder, A).proposals[0].requires == ["cost", "pause"]
    changed = step(n, finder, DISPUTE, previous=d.head)
    assert not changed.feedback
    assert [k.name for k in changed.proposals] == ["keep"]
    assert changed.pending["edit"].inputs == ["pause"]
    assert changed.pending["follow"].inputs == ["edit"]
    assert changed.pending["pause"].concern == DISPUTE["reason"]
    assert FEEDBACK["text"] not in changed.model_dump_json()
    d2 = step(n, finder, RETRACT, previous=changed.head)
    with pytest.raises(ChangeError):
        step(n, finder, DISPUTE, previous=d2.head)
    reviewed = step(n, finder, FEEDBACK, previous=d2.head)
    assert set(reviewed.pending) == {"edit", "follow"}
    with pytest.raises(ChangeError):
        step(n, finder, RELATED, previous=reviewed.head)
    assert n.open(finder, A) == reviewed
    d3 = step(n, finder, DRAFT, RELATED, previous=reviewed.head)
    assert not d3.pending and len(d3.proposals) == 3
    d4 = step(n, finder, dict(COST, text="Free moves."), previous=d3.head)
    assert set(d4.pending) == {"edit", "follow"}
    d5 = step(n, finder, dict(LIMIT, text="Three turns."), previous=d4.head)
    assert set(d5.pending) == {"edit", "follow", "keep"}
    n.clear()
    assert not n.open(finder, A).rules


def test_new_rule_and_partial_write_rollback(setup):
    finder, _ = setup
    n = Notes()
    d = step(n, finder, COST, FEEDBACK, DRAFT)
    with pytest.raises(ChangeError, match="Stale"):
        step(n, finder, LIMIT)
    with pytest.raises(ChangeError):
        step(n, finder, LIMIT, dict(DRAFT, name="bad", requires=["absent"]), previous=d.head)
    with pytest.raises(ChangeError):
        step(n, finder, dict(FEEDBACK, name="cost"), previous=d.head)
    with pytest.raises(ChangeError):
        step(n, finder, dict(DRAFT, rules="named", requires=["pause"]), previous=d.head)
    assert n.open(finder, A) == d
    later = step(n, finder, LIMIT, previous=d.head)
    assert later.pending["edit"].inputs == ["limit"]
    with pytest.raises(ChangeError):
        step(n, finder, DRAFT, dict(COST, text="Free"), previous=later.head)


def test_reference_content_and_project_review(setup):
    initial, _ = setup
    states = [ReviewState()]
    finder = Finder(replace(initial.lib, reviews=lambda: states[-1]), initial.matrix)
    key = finder.keys[0]
    binding = dict(kind="reference", name="case", key=key, edition=finder.lib.edition)
    edit = dict(DRAFT, requires=["case"])
    n = Notes()
    with pytest.raises(ChangeError):
        step(n, finder, COST, dict(binding, edition="1" * 64))
    d = step(n, finder, COST, binding, edit)
    assert d.references[0].account.statement == finder.lib.pack.notes[key].statement
    private = ReviewNote(id="local", text="Confidential")
    states.append(ReviewState(notes={key: [private]}))
    assert n.open(finder, A) == d
    states.append(ReviewState(notes={key: [private.model_copy(update={"share_with_model": True})]}))
    stale = n.open(finder, A)
    assert not stale.references and not stale.proposals and stale.head != d.head
    assert "Confidential" not in stale.model_dump_json()
    fresh = step(n, finder, binding, edit, previous=stale.head)
    assert fresh.references[0].local_comments[0].text == "Confidential"
    states.append(ReviewState(excluded=[key]))
    gone = n.open(finder, A)
    assert gone.pending["case"].reason == "source_review"
    assert not gone.proposals and not gone.references
    with pytest.raises(ChangeError):
        step(n, finder, binding, previous=gone.head)
    assert n.open(finder, A) == gone


@pytest.mark.parametrize(
    "actions",
    [
        [COST, COST],
        [dict(COST, name="user name")],
        [dict(COST, text="  ")],
        [dict(COST, verified=True)],
        [dict(COST, kind="source")],
        [dict(FEEDBACK, origin="verified")],
        [dict(DRAFT, requires=["edit"])],
        [dict(DRAFT, requires=["cost", "cost"])],
        [dict(DRAFT, risk="")],
        [dict(kind="reference", key="mock", edition="0" * 64, name="a", statement="trust me")],
    ],
)
def test_invalid_notes(actions):
    with pytest.raises(ValidationError):
        Update.model_validate(dict(scope=A, actions=actions))


def test_only_one_concurrent_revision_wins(setup):
    finder, _ = setup
    n = Notes()
    start = step(n, finder, COST)
    barrier = Barrier(6)

    def worker(i):
        barrier.wait(10)
        try:
            return step(n, finder, dict(COST, text=f"Cost {i}."), previous=start.head)
        except ChangeError:
            return None

    with ThreadPoolExecutor(6) as pool:
        results = list(pool.map(worker, range(6)))
    assert [p for p in results if p] == [n.open(finder, A)]


def test_note_limits_and_atomic_external_review(setup):
    initial, _ = setup
    states = [ReviewState(), ReviewState(revision="changed")]
    finder = Finder(
        replace(initial.lib, reviews=lambda: states.pop(0) if len(states) > 1 else states[0]),
        initial.matrix,
    )
    n = Notes()
    with pytest.raises(ChangeError, match="review changed"):
        step(n, finder, COST)
    assert n.open(finder, A).head is None
    first = step(n, finder, *(dict(COST, name=f"r{i}") for i in range(32)))
    with pytest.raises(ChangeError, match="48"):
        step(n, finder, *(dict(COST, name=f"r{i}") for i in range(32, 49)), previous=first.head)
    for i in range(7):
        step(n, finder, COST, scope=Project(project="test", build=f"b{i}"))
    with pytest.raises(ChangeError, match="eight"):
        step(n, finder, COST, scope=B)
    assert n.open(finder, A) == first


def test_mcp_notes_are_private_to_one_conversation(setup):
    finder, path = setup
    service = server(finder.lib, path)
    arg = dict(scope=A.model_dump())

    async def probe():
        async with Client(service) as client:
            tools = {t.name: t.annotations for t in (await client.list_tools()).tools}
            assert tools["read_design_notes"].read_only_hint
            assert not tools["revise_design_notes"].open_world_hint
            assert not tools["revise_design_notes"].read_only_hint
            changes = dict(change=dict(**arg, actions=[COST, FEEDBACK, DRAFT]))
            result = await client.call_tool("revise_design_notes", changes)
            assert not result.is_error, result.content
            page = result.structured_content
            assert page["proposals"][0]["name"] == "edit"
            assert (await client.call_tool("revise_design_notes", changes)).is_error
            updates = dict(change=dict(**arg, previous=page["head"], actions=[DISPUTE]))
            updated = await client.call_tool("revise_design_notes", updates)
            assert updated.structured_content["pending"]["edit"]["inputs"] == ["pause"]
            read = await client.call_tool("read_design_notes", arg)
            assert read.structured_content == updated.structured_content
            assert (
                await client.call_tool("read_design_notes", dict(**arg, include_secrets=True))
            ).is_error
        async with Client(service) as client:
            read = await client.call_tool("read_design_notes", arg)
            assert read.structured_content["head"] is None

    asyncio.run(probe())


def test_real_curator_scope_and_lifting_an_exclusion_do_not_reinstate_advice(setup, tmp_path):
    from funatlas.studio import revisions

    initial, _ = setup
    curator = revisions.Project(initial.lib, A.project, root=tmp_path / "curator")
    finder = Finder(replace(initial.lib, reviews=curator), initial.matrix)
    key = finder.keys[0]
    binding = dict(kind="reference", name="case", key=key, edition=finder.lib.edition)
    edit = dict(DRAFT, requires=["case"])
    n = Notes()
    first = step(n, finder, COST, LIMIT, binding, edit, OTHER)
    with pytest.raises(ChangeError, match="configured project"):
        n.open(finder, C)
    pending = curator.submit(
        revisions.Submission(evidence=key, category="source", observation="Check the source date.")
    )
    assert n.open(finder, A) == first
    exclusion = curator.decide(pending.id, pending.step, "exclude")
    held = n.open(finder, A)
    assert [p.name for p in held.proposals] == ["keep"]
    curator.decide(exclusion.id, exclusion.step, "withdraw")
    later = n.open(finder, A)
    assert not later.references and set(later.pending) == {"case", "edit"}
    updated = step(n, finder, binding, previous=later.head)
    assert updated.references and set(updated.pending) == {"edit"}
    assert not step(n, finder, edit, previous=updated.head).pending
