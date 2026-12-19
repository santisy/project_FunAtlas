"""Test project-local evidence review and reversible, operator-approved dataset updates."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace

import pytest

from funatlas.studio import updates
from funatlas.studio.revisions import Submission
from scripts.companion import operator
from scripts.companion.journal import Brief, Decision, Journal
from scripts.companion.knowledge import assemble
from scripts.companion.search import Query, Scope, Search
from tests.studio.test_v4_updates import addition, observation

SOW = "g2666510-r5aa94ea6d7751f-903d472f1f"
BRIEF = Brief(goal="Keep route planning important.", rules=("Exactly four actions.",))
PROPOSAL = Decision(
    change="Show the next crop.",
    rationale="Let the player plan two actions.",
    test="Compare the same opening with a hidden field.",
    reconsider_if="All paths finish by waiting.",
    references=(SOW,),
)


def remember(store):
    rev = store.set_brief(BRIEF, store.state().cursor)
    return store.decide(PROPOSAL, rev, question="What should be visible?", turn="test")


def test_prior_state_and_project_isolation(tmp_path, knowledge):
    a = Journal(knowledge, "red", tmp_path)
    receipt = remember(a)
    b = Journal(knowledge, "blue", tmp_path)
    assert b.history()["brief"] is None
    assert not b.history()["maker_proposals"]
    again = Journal(knowledge, "red", tmp_path)
    assert again.state().cursor == receipt["revision"]
    assert again.history()["maker_proposals"][0]["references"] == [SOW]
    changed = BRIEF.model_copy(update={"goal": "Give the farmer a speed challenge."})
    rev = again.set_brief(changed, again.state().cursor)
    assert a.history()["invalidated"] == 1
    assert a.history()["maker_proposals"] == []
    with pytest.raises(ValueError, match="history changed"):
        a.set_brief(BRIEF, receipt["revision"])
    assert a.set_brief(BRIEF, rev) != receipt["revision"]
    assert again.history()["invalidated"] == 1
    with pytest.raises(ValueError):
        Journal(knowledge, "../red", tmp_path)


def test_concurrent_maker_requests_cannot_overwrite_one_another(tmp_path, knowledge):
    journal = Journal(knowledge, "casual", tmp_path)
    first = journal.state().cursor

    def change(i):
        try:
            journal.set_brief(BRIEF.model_copy(update={"goal": f"Goal {i}"}), first)
        except ValueError:
            return False
        return True

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sum(pool.map(change, range(4))) == 1


def test_pending_reviews_cannot_replace_facts_or_promote_themselves(tmp_path, knowledge):
    a = Journal(knowledge, "test", tmp_path)
    remember(a)
    queue = operator.project(knowledge, "test", tmp_path)
    issue = Submission(
        evidence=SOW, category="scope", observation="An older farm may have different orders."
    )
    receipt = a.project.submit(issue)
    assert queue.submit(issue) == receipt
    assert not a.project().excluded and not a.project().notes
    assert not a.history()["maker_proposals"]
    assert a.history()["recent_invalidations"][0]["changed"] == ["reference review"]
    queue.decide(receipt.id, 1, "exclude")
    assert a.project().excluded == [SOW]
    with pytest.raises(ValueError):
        queue.decide(receipt.id, 1, "dismiss")
    queue.decide(receipt.id, 2, "withdraw")
    assert not a.project().excluded
    assert not a.history()["maker_proposals"]
    assert len(queue.entries(history=True)) == 3


def test_browser_and_edition_rollback_cannot_revive_old_conclusions(tmp_path, knowledge):
    a = Journal(knowledge, "farm", tmp_path, runtime="a" * 64)
    trial = dict(runtime="a" * 64, report="c" * 64, action="go north")
    a.record_browser(trial, a.state().cursor)
    remember(a)
    assert a.history()["browser"] is None  # The brief changed after that report.
    a.record_browser(trial, a.state().cursor)
    assert a.history()["invalidated"] == 1
    remember(a)
    assert a.history()["browser"] == trial
    a.bind_build("b" * 64)
    with pytest.raises(ValueError, match="different game"):
        a.record_browser(trial, a.state().cursor)
    assert not a.history()["browser"] and not a.history()["maker_proposals"]
    a.bind_build("a" * 64)
    assert a.previous_browser(trial["report"]) == trial
    assert a.history()["invalidated"] == 2 and not a.history()["browser"]
    remember(a)
    newer = Journal(replace(knowledge, revision="d" * 64), "farm", tmp_path, runtime="a" * 64)
    assert not newer.history()["maker_proposals"]
    with pytest.raises(ValueError, match="Another session"):
        a.history()
    restored = Journal(knowledge, "farm", tmp_path, runtime="a" * 64)
    assert not restored.history()["maker_proposals"]


def test_refresh_rebuilds_search_only_after_exact_approval(book, knowledge, tmp_path):
    state = updates.initial(knowledge.pack)
    row = observation(state, body=b"A unique private sample on the nineteenth.")
    d = addition(state, row)
    with pytest.raises(ValueError):
        updates.approve(state, d, tmp_path, expected="0" * 64)
    assert row.note.key not in knowledge.index
    digest = updates.digest(d)
    path = updates.approve(state, d, tmp_path, expected=digest)
    child = assemble(book, path)
    assert child.revision != knowledge.revision and child.pack.revision == digest
    assert child.index[row.note.key].admission == "operator_update"
    with closing(Search(child)) as s:
        q = Query(text="One player liked the extra draw.", scope=Scope(app=row.app))
        assert row.note.key in s.run(q).keys
        assert row.note.key not in s.run(q, public=True).keys
        with pytest.raises(ValueError):
            s.model_rows((row.note.key,))
    assert row.note.key not in updates.load(knowledge.pack, None).pack.notes
    with pytest.raises(ValueError):
        child.inspect(SOW, knowledge.index[SOW].receipt)
    with pytest.raises(ValueError):
        updates.apply(updates.load(knowledge.pack, path), d)
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(ValueError):
        updates.load(knowledge.pack, path)


def test_cli_live_and_operator_flags_cannot_be_inferred():
    parser = operator.parser()
    with pytest.raises(SystemExit):
        parser.parse_args(["capture", "--apps", "123", "--private", "/tmp/root"])
    assert not parser.parse_args(["stage", "--private", "/tmp/root"]).live
    with pytest.raises(SystemExit):
        parser.parse_args(["approve", "--directory", "somewhere", "--private", "/tmp/root"])


def test_revisit_keeps_history_separate_and_replacement_supersedes_the_earlier_idea(
    tmp_path, knowledge
):
    from scripts.companion.journal import Reflection

    a = Journal(knowledge, "farm", tmp_path)
    other = Journal(knowledge, "farm2", tmp_path)
    saved = remember(a)
    ident = saved["id"]
    with pytest.raises(ValueError, match="proposal ID"):
        other.history(revisit=ident)
    with pytest.raises(ValueError, match="proposal ID"):
        a.history(revisit=a.state().scope["brief"])
    review = Reflection(previous=ident, action="revise", reason="The field can be left idle.")
    update = PROPOSAL.model_copy(update={"reflection": review, "change": "Choose a field."})
    follow = a.decide(update, a.state().cursor, question="Keep the old crop?", turn="new")
    history = a.history()
    assert "requested_proposal" not in history
    assert [r["id"] for r in history["maker_proposals"]] == [follow["id"]]
    old = a.history(revisit=ident)["requested_proposal"]
    assert old["latest_followup"] == follow["id"] and old["changed"] == ["follow-up"]
    assert old["maker_proposal"]["reconsider_if"] == PROPOSAL.reconsider_if
    assert not old["repeated_prior_routes"]
    other.set_brief(BRIEF, other.state().cursor)
    with pytest.raises(ValueError, match="proposal ID"):
        other.decide(update, other.state().cursor, question="Why?", turn="test")
    a.bind_build("a" * 64)
    assert a.history()["invalidated"] == 2 and not a.history()["maker_proposals"]
    assert "runtime" in a.history(revisit=ident)["requested_proposal"]["changed"]


def test_assessments_bind_only_to_the_actual_current_report(tmp_path, knowledge):
    from scripts.companion.journal import Reflection

    a = Journal(knowledge, "test", tmp_path, runtime="a" * 64)
    a.set_brief(BRIEF, a.state().cursor)
    a.record_browser(dict(runtime="a" * 64, report="1" * 64, status="partial"), a.state().cursor)
    prior = remember(a)["id"]
    a.bind_build("b" * 64)
    r = Reflection(
        previous=prior, action="unresolved", reason="Timing still unclear.", report="2" * 64
    )
    edit = PROPOSAL.model_copy(update={"reflection": r})

    def record():
        return a.decide(edit, a.state().cursor, question="What changed?", turn="test")

    with pytest.raises(ValueError, match="verified playtest"):
        record()
    after = dict(runtime="b" * 64, report="2" * 64, status="withdrawn")
    a.record_browser(after, a.state().cursor)
    with pytest.raises(ValueError, match="verified playtest"):
        record()
    a.record_browser(
        {
            **after,
            "status": "partial",
            "routes": [{"stopped": None}],
            "retest": {"previous": "1" * 64},
        },
        a.state().cursor,
    )
    record()
    reopened = Journal(knowledge, "test", tmp_path, runtime="b" * 64)
    out = reopened.history(revisit=prior)
    assert out["requested_proposal"]["repeated_prior_routes"]
    assert out["maker_proposals"][0]["reflection"]["action"] == "unresolved"
    assert out["maker_proposals"][0]["reflection"]["report"] == after["report"]
    assert not reopened.project().notes
