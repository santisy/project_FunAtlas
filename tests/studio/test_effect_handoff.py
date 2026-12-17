from dataclasses import replace

import pytest

from funatlas.studio.discovery import cite
from funatlas.studio.snapshot import load
from research.maker_workflows.effects.answer_choice import Answer, choose
from research.maker_workflows.effects.continuity import Previous, revisit
from research.maker_workflows.effects.handoff import inspect_selection, offer


@pytest.fixture(scope="module")
def fixture():
    pack = load().pack
    keys = tuple(
        k
        for k, n in pack.notes.items()
        if pack.sources[n.source].channel == "review" and pack.genres.get(pack.apps[k]) == "puzzle"
    )[:4]
    assert len(keys) == 4
    return pack, keys


def test_exact_question_order_and_edition(fixture):
    pack, keys = fixture
    question = "When do players try a hint?"
    args = (pack, question, "puzzle", keys)
    allowed = frozenset()
    view = offer(*args, excluded=allowed)
    assert len(view.accounts) == len(keys)
    for i, k in enumerate(keys, 1):
        assert view.accounts[i - 1].slot == i
        assert inspect_selection(*args, view.binding, i, excluded=allowed) == cite(pack, k)
    assert inspect_selection(*args, view.binding, 0, excluded=allowed) is None
    for bad in (True, 1.0, -1, len(keys) + 1):
        with pytest.raises(ValueError):
            inspect_selection(*args, view.binding, bad, excluded=allowed)
    for stale in (
        (replace(pack, revision="0" * 64), question, "puzzle", keys),
        (pack, question + " When stuck?", "puzzle", keys),
        (pack, question, "puzzle", keys[::-1]),
    ):
        with pytest.raises(ValueError):
            inspect_selection(*stale, view.binding, 1, excluded=allowed)
    with pytest.raises(ValueError):
        inspect_selection(*args, view.binding, 1, excluded=frozenset({keys[0]}))


def test_scope_precedes_offering(fixture):
    pack, keys = fixture
    other = next(
        k
        for k, n in pack.notes.items()
        if pack.sources[n.source].channel == "announcement"
        and pack.genres.get(pack.apps[k]) == "puzzle"
    )
    for seq in ((other,), ("unknown",), keys * 2, keys * 7):
        with pytest.raises(ValueError):
            offer(pack, "Where?", "puzzle", seq, excluded=frozenset())
    with pytest.raises(ValueError):
        offer(pack, "Where?", "idle", keys, excluded=frozenset())


def test_repeat_reinstates_only_an_unchanged_permitted_selection(fixture):
    pack, keys = fixture
    phrase = "What happened next?"
    original = offer(pack, phrase, "puzzle", keys[:2], excluded=frozenset())
    prior = Previous("maker", "puzzle", phrase, keys[:2], original.binding, 1)
    new = replace(pack, revision="a" * 64)
    args = dict(
        prior=prior,
        project="maker",
        question=phrase,
        genre="puzzle",
        keys=keys[2:],
        excluded=frozenset(),
    )

    def run(**updates):
        return revisit(pack, new, **{**args, **updates})

    assert run() == (keys[2], keys[0])
    assert run(keys=()) == ()
    for edit in (
        dict(project="elsewhere"),
        dict(question=phrase + " Why?"),
        dict(excluded=frozenset({keys[0]})),
        dict(prior=None),
        dict(prior=replace(prior, slot=0)),
    ):
        assert run(**edit) == keys[2:]
    with pytest.raises(ValueError):
        run(prior=replace(prior, binding="0" * 64))
    change = pack.notes[keys[0]].model_copy(update=dict(statement="A different paraphrase."))
    different = replace(new, notes={**new.notes, keys[0]: change})
    assert revisit(pack, different, **args) == keys[2:]
    assert (
        revisit(
            pack, replace(new, notes={k: r for k, r in pack.notes.items() if k != keys[0]}), **args
        )
        == keys[2:]
    )


def test_second_route_preserves_whole_replies_and_cost_paths():
    fixed = Answer("insufficient", ("a", "b"), ("a",))
    broad = Answer("explanation", ("a", "b"), ("a", "b"))
    direct = Answer("explanation", ("a",), ("a",))
    missing = Answer("insufficient", (), ())
    assert choose(direct, broad, fixed).read == ("fixed",)
    assert choose(fixed, broad).use == "standard"
    assert choose(fixed, direct).use == "fixed"
    assert choose(missing, missing).use == "fixed"
    special = choose(missing, missing, direct)
    assert special.use == "expanded"
    assert special.read == ("fixed", "standard", "expanded")
    for bad in (("b",), ("a", "a")):
        with pytest.raises(ValueError):
            Answer("explanation", ("a",), bad)
