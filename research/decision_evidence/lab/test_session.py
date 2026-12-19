"""Real snapshot and private session tests, including dependency changes after assessment."""

from contextlib import closing

import pytest

from funatlas.studio.revision_types import ReviewState

from .. import context
from ..common import read
from .acceptance import BRIEF, SOURCE, example
from .examples import examples
from .library import Inspect, Released, Search, cleared
from .session import Challenge, Session, SetBrief, Submission

OTHER = "g2466240-n8039d2b6b160a5-675f9a7c28"


@pytest.fixture(scope="module")
def book():
    with closing(Released()) as library:
        yield library


def proposal(session):
    version = session.set_brief(SetBrief(brief=BRIEF)).revision
    source = session.open(Inspect(key=SOURCE)).source
    item = example(version, source.model_dump(), 1)
    return source, Submission.model_validate(item)


def test_evidence_counts_scope_and_links(book):
    assert len(book.docs) == 19397 and len(book.available()) == 18924
    with pytest.raises(ValueError):
        book.open(Inspect(key="obelisk-patch05-b"), book.docs)
    with pytest.raises(ValueError):
        cleared(book.docs, {"unmatched": []})
    assert len(book.more) == 24
    active = book.available()
    for key in book.more:
        record = book.open(Inspect(key=key), active)
        assert record.role == "developer" and record.link and record.context
        assert record.context.witness.zone in {"before", "span", "after"}
        assert record.context.context.end >= record.original_span.end
        assert record.context.context.start <= record.original_span.start
    preview = book.open(Inspect(key="g486860-n50247f3ed64973-4737cf5385"), active)
    assert preview.context.branch.start > preview.context.context.end
    assert "test branch" in preview.scope
    wiki = book.open(Inspect(key="g1098100-w1381496420-1d0a732c89"), active)
    assert "CC BY-SA" in wiki.attribution and "oldid=" in wiki.link
    player = book.open(Inspect(key="g1599600-r32a4cb0badf5c6-8e44a9cfda"), active)
    assert player.link is None and player.role == "player"
    blocked = min(book.docs.keys() - book.allowed)
    with pytest.raises(ValueError):
        book.open(Inspect(key=blocked), book.docs)


def test_exact_receipt_and_tampered_claim(book):
    source = book.open(Inspect(key=SOURCE), book.allowed).source
    with pytest.raises(ValueError, match="Stale"):
        book.open(Inspect(key=OTHER, receipt=source.receipt), book.allowed)
    altered = read(context.CONTEXT)
    active = next(r for r in altered["entries"] if r["decision"] == "keep")
    active["attachment"]["detail"] = "A single altered assertion."
    with pytest.raises(ValueError, match="Modified"):
        context.validate(book.pack, altered)
    rejected = next(r for r in altered["entries"] if r["decision"] == "drop")
    rejected["attachment"] = active["attachment"]
    with pytest.raises(ValueError):
        context.validate(book.pack, altered)


def test_local_check_does_not_open_a_corpus_without_references():
    state = Session(lambda: pytest.fail("Unnecessary search index access"))
    version = state.set_brief(SetBrief(brief=BRIEF)).revision
    item = example(version, {}, 1)
    item["idea"]["analogies"].clear()
    report = state.assess(Submission.model_validate(item))
    assert state.review(report.name) == report
    assert state.status().reports[0].receipt == report.receipt


def test_role_title_and_inference_controls(book):
    state = Session(book)
    src = state.search(
        Search(question="order terminal", role="developer", app=3561900, with_context=True)
    )
    assert [r.source.key for r in src.candidates] == [SOURCE]
    assert not state.search(
        Search(question="terminal", role="player", with_context=True)
    ).candidates
    assert not state.search(Search(question='" OR 1=1 --', role="rule", app=3561900)).candidates
    assert not state.search(Search(question="zzzzzzzxxyyqqrr")).candidates
    assert not state.search(Search(question="are the of the")).candidates
    with pytest.raises(ValueError, match="Unknown app"):
        state.search(Search(question="words", app=999999999))
    assert all(
        r.role == "player" for r in state.search(Search(question="wait", role="player")).candidates
    )


def test_objection_is_scoped_and_surviving_citations_remain_visible(book):
    state = Session(book)
    source, item = proposal(state)
    another = state.open(Inspect(key=OTHER))
    examples = item.model_dump()
    examples["idea"]["analogies"].append(
        dict(examples["idea"]["analogies"][0], source=another.source.model_dump())
    )
    accepted = state.assess(Submission.model_validate(examples))
    assert accepted.distinct_documents == 2 and accepted.maker_hypothesis
    duplicate = item.model_dump()
    duplicate["idea"]["name"] = "duplicate"
    duplicate["idea"]["analogies"] *= 2
    with pytest.raises(ValueError, match="once"):
        state.assess(Submission.model_validate(duplicate))
    state.challenge(Challenge(revision=item.revision, source=source, objection="Wrong mode"))
    view = state.review(item.idea.name)
    assert view.status == "withheld" and not view.maker_hypothesis
    assert [r.source for r in view.records] == [another.source]
    assert not state.search(
        Search(question="order terminal", app=3561900, with_context=True)
    ).candidates
    with pytest.raises(ValueError, match="withdrawn"):
        state.open(Inspect(key=SOURCE))
    fresh = Session(book)
    assert not fresh.status().reports
    assert fresh.open(Inspect(key=SOURCE)).source == source


def test_project_update_is_rechecked_on_every_operation(book, monkeypatch):
    s = Session(book)
    source, item = proposal(s)
    before = s.assess(item)
    monkeypatch.setattr(book, "reviews", lambda: ReviewState(excluded=[SOURCE]))
    assert s.review(before.name).holds[0].code == "unavailable"
    assert s.status().reports[0].status == "withheld"
    assert not s.search(
        Search(question="active terminal", app=3561900, with_context=True)
    ).candidates
    with pytest.raises(ValueError):
        s.open(Inspect(key=source.key))
    assert not s.review(before.name).records


def test_changes_in_brief_and_assertions_cannot_silently_survive(book):
    s = Session(book)
    _, item = proposal(s)
    with pytest.raises(ValueError):
        s.set_brief(SetBrief(brief=BRIEF))
    result = s.assess(item)
    altered = result.maker_hypothesis
    altered.analogies.clear()
    assert s.review(item.idea.name).maker_hypothesis.analogies
    result.checks.rules.clear()
    assert s.review(item.idea.name).checks.rules
    with pytest.raises(ValueError):
        s.assess(item)
    next_state = s.set_brief(SetBrief(brief=dict(BRIEF, build="version-b"), previous=item.revision))
    assert next_state.revision != item.revision and next_state.reports[0].status == "withheld"
    assert s.review(item.idea.name).checks is None
    with pytest.raises(ValueError):
        s.assess(item)
    with pytest.raises(ValueError, match="project"):
        s.set_brief(SetBrief(brief=dict(BRIEF, project="other"), previous=next_state.revision))
    assert s.status() == next_state


def test_flags_are_examples_not_labeled_training_rows(book):
    rows = examples(book)
    assert [r["original"]["result"]["status"] for r in rows] == [
        "breach",
        "breach",
        "breach",
        "incomplete",
    ]
    assert all(r["revision"]["result"]["status"] == "within_sample" for r in rows)
    assert all(r["original"]["rules"] == r["revision"]["rules"] for r in rows)


def test_full_ranking_then_screening_and_prior_exclusions():
    # A disallowed item appears in the pool but must not move the other items before fusion.
    class Index:
        keys = ("safe", "hidden", "withdrawn")

        def __init__(self):
            self.docs = dict.fromkeys(self.keys)

        allowed = frozenset(["safe", "withdrawn"])
        view = True
        method = "bm25_e5"

        def candidates(self, question, excluded, limit):
            assert excluded == {"withdrawn"} and limit == 16
            return ["hidden"]

    result = Released.search(Index(), Search(question="q"), {"safe"})
    assert result.eligible == 1 and not result.candidates
