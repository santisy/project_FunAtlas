"""A local search key cannot create a new observation or relax the original project scope."""

import json
from dataclasses import replace
from itertools import permutations

import pytest
from pydantic import ValidationError

from funatlas.studio import handbook as hb
from funatlas.studio import investigation_prompts as ip
from funatlas.studio.evidence_search import Finder, Question
from funatlas.studio.handbook_search import Shelf, combine
from funatlas.studio.investigation import ROUTES, Investigation
from funatlas.studio.revision_types import ReviewState
from tests.studio import test_evidence_brief as samples

dataset = samples.dataset
setup = samples.setup


def completion(obj, **edits):
    value = samples.Recorded()("brief-plan", {})
    return value.model_copy(update={"content": json.dumps(obj), **edits})


def build_book(finder):
    pages = []
    for g in ("idle", "puzzle"):
        members = [k for k in finder.keys if finder.lib.pack.genres[finder.lib.pack.apps[k]] == g]
        for p in range(0, len(members), 4):
            keys = members[p : p + 4]
            pages.append(
                hb.Page(
                    title="Buying an offline upgrade",
                    genre=g,
                    entries=tuple(
                        hb.Entry(key=k, attitude=("+", "-", "=", "?")[j])
                        for j, k in enumerate(keys)
                    ),
                    headings=tuple(
                        hb.Heading(
                            key=k, summary="A player spent their offline savings on an upgrade."
                        )
                        for k in keys[:2]
                    ),
                )
            )
    return hb.Book(dataset=finder.lib.pack.revision, pages=tuple(pages))


def mounted(finder, root):
    book = build_book(finder)
    path = root / "notes.json"
    path.write_text(book.model_dump_json())
    book = hb.Book.load(path, finder.lib.pack, book.revision)
    index = root / "book.f32"
    index.write_bytes(hb.vectors(book, finder.lib.encoder))
    return Shelf(book, hb.load_vectors(book, index), finder)


def test_fusion_permutation_independent():
    cases = (["z", "a", "c"], ["x", "z", "c", "a"], ["a", "b", "c", "z"])
    assert len({tuple(combine(*items)) for items in permutations(cases)}) == 1
    assert combine(["x", "x", "y"], ["y", "x"]) == ["x", "y"]
    assert combine([str(i) for i in range(500)]) == [str(i) for i in range(40)]


def test_heading_scope(setup, tmp_path):
    finder, _ = setup
    book = mounted(finder, tmp_path).book
    page = book.pages[0]
    with pytest.raises(ValidationError):
        hb.Page.model_validate(
            dict(
                title=page.title,
                genre=page.genre,
                entries=page.entries,
                headings=[page.headings[0], page.headings[0]],
            )
        )
    with pytest.raises(ValueError, match="omits"):
        book.model_copy(update={"pages": book.pages[1:]}).validate_pack(finder.lib.pack)
    with pytest.raises(ValueError, match="different"):
        book.model_copy(update={"dataset": "4" * 64}).validate_pack(finder.lib.pack)
    with pytest.raises(ValueError, match="repeated"):
        book.model_copy(update={"pages": (*book.pages, page)}).validate_pack(finder.lib.pack)
    with pytest.raises(ValueError, match="signature"):
        hb.Book.load(tmp_path / "notes.json", finder.lib.pack, "4" * 64)
    with pytest.raises(ValueError, match="matrix"):
        hb.load_vectors(book.model_copy(update={"pages": book.pages[::-1]}), tmp_path / "book.f32")
    p = tmp_path / "book.f32"
    data = bytearray(p.read_bytes())
    data[100] ^= 1
    p.write_bytes(data)
    with pytest.raises(ValueError, match="changed"):
        hb.load_vectors(book, p)
    p.write_bytes(b"")
    with pytest.raises(ValueError, match="matrix"):
        hb.load_vectors(book, p)
    p = tmp_path / "notes.json"
    p.write_text('{"pages":1,"pages":2}')
    with pytest.raises(ValueError, match="Duplicate"):
        hb.Book.load(p, finder.lib.pack, book.revision)


def test_handbook_project_and_edition(setup, tmp_path):
    finder, _ = setup
    shelf = mounted(finder, tmp_path)
    first = shelf.book.pages[0].entries
    a, b = (e.key for e in first[:2])
    ids = list(range(len(finder.keys)))
    visible = shelf.visible(ids)
    assert 0 in visible
    assert 0 in shelf.words("offline", set(visible))
    assert not shelf.words("?", set(visible))
    assert shelf.related(0, visible)
    assert all(shelf.book.pages[i].genre == "idle" for i in shelf.related(0, visible))
    blocked = shelf.visible([i for i in ids if i != finder.index[a]])
    assert 0 not in blocked
    assert shelf.hints(blocked, [a, b], opinions=True) == {}
    assert shelf.hints(visible, [a, b], opinions=True)[b]["view"] == "-"
    assert "view" not in shelf.hints(visible, [a], opinions=False)[a]
    assert shelf.route([], "offline", [a], [a], [], opinions=True).keys == ()
    with pytest.raises(ValueError, match="absent"):
        shelf.related(0, blocked)
    with pytest.raises(ValueError, match="edition"):
        Investigation(Finder(finder.lib, finder.matrix), Question(**samples.REQUEST), shelf)
    with pytest.raises(ValueError, match="index"):
        Shelf(shelf.book, shelf.matrix[1:], finder)
    subset = shelf.route(visible, "offline", [a, b], [a], [a], opinions=True)
    assert a not in subset.keys and b in subset.keys
    assert not set(shelf.route(blocked, "offline", [a, b], [a], [a], opinions=True).keys) & {a, b}


def test_investigation_four_methods_and_drift(setup, tmp_path):
    initial, _ = setup
    changed = ReviewState()
    finder = Finder(replace(initial.lib, reviews=lambda: changed), initial.matrix)
    shelf = mounted(finder, tmp_path)
    q = Question(**samples.REQUEST)
    trial = Investigation(finder, q, shelf)
    plan = ip.Focus(
        "contrast",
        ("returning players", "time offline"),
        ("buying after returning", "waiting offline"),
        True,
    )
    keys = trial.open(plan)
    assert len(keys) <= ip.WINDOW
    who = ip.codes(q, keys)
    msg = json.loads(trial.read_request(plan, keys)["messages"][1]["content"])
    assert sorted(map(int, msg["reports"])) == sorted(who)
    assert "keys" not in msg
    picked = ip.inspect(
        completion(
            dict(
                keep=[who[1], who[3]],
                status="partial",
                gap="New reward just out of reach",
                alternative=None,
            )
        ),
        who,
    )
    for method in ROUTES:
        s = trial.supplement(method, plan, keys, picked)
        assert len(s.keys) <= ip.WINDOW and set(keys).isdisjoint(s.keys)
        assert s.queries == (plan.search if method == "hybrid" else picked.next)
        assert set(s.hints) <= set(s.keys)
        if method in ("hybrid", "follow"):
            assert not s.hints
        else:
            assert s.visited and s.hints
        version = trial.choose_request(plan, keys, picked, s)
        body = json.loads(version["messages"][1]["content"])
        assert set(body) == {"question", "mode", "prior", "candidates"}
        assert body["prior"] == [finder.lib.pack.notes[k].statement for k in (keys[1], keys[3])]
        pick = ip.codes(q, s.keys)
        r = trial.result(plan, keys, picked, s, completion(dict(keep=[pick[0]])))
        assert r.picked == (s.keys[0],)
        assert len(r.keys) == 8 and r.failed == ()
        bad = trial.result(plan, keys, picked, s, completion(dict(keep=[2, 6])))
        assert bad.failed == ("select",) and not bad.picked
        with pytest.raises(ValueError, match="candidate"):
            trial.choose_request(plan, keys, picked, replace(s, keys=(keys[0],)))
        with pytest.raises(ValueError, match="changed"):
            trial.result(plan, keys, picked, replace(s, keys=(keys[0],)), None)
    with pytest.raises(ValueError, match="prior"):
        trial.supplement("hybrid", plan, keys[::-1], picked)
    with pytest.raises(ValueError, match="requires"):
        Investigation(finder, q).supplement("pages", plan, keys, picked)
    with pytest.raises(ValueError, match="outside"):
        trial._distinct(
            [
                next(
                    k
                    for k in finder.keys
                    if finder.lib.pack.genres[finder.lib.pack.apps[k]] != "idle"
                )
            ]
        )
    changed = ReviewState(excluded=[keys[0]])
    with pytest.raises(ValueError, match="changed"):
        trial.open(plan)


def test_focus_and_validation():
    q = Question(**samples.REQUEST)
    plan = dict(mode="account", first="time offline", second=None, one="wait a few hours", two=None)
    assert set(json.loads(ip.initial(q)["messages"][1]["content"])) == {"question", "genre"}
    assert ip.focus(q, completion(plan)).valid
    both = plan | dict(mode="contrast", second="time offline", two="idle cost of waiting")
    assert ip.focus(q, completion(both)).parts == ("time offline",)
    for edit in [
        dict(mode="design"),
        dict(first="not a quote"),
        dict(one=" "),
        dict(keep=[2]),
        dict(first=123),
        dict(second=[]),
    ]:
        assert not ip.focus(q, completion(plan | edit)).valid
    codes = ip.codes(q, [str(i) for i in range(300)])
    assert len(set(codes)) == 300 and min(codes) >= 100
    assert ip.select(completion(dict(keep=[codes[3]])), codes) == (3,)
    assert ip.select(completion({}, content='{"keep":[],"keep":[132]}'), codes) is None
    assert not ip.inspect(completion({}, finish="length"), codes).valid
    assert not ip.inspect(
        completion(dict(status="complete", keep=[], gap="check condition", alternative=None)), codes
    ).valid
    assert ip.select(completion({}, content="<malformed>"), codes) is None
    assert ip.select(completion(dict(keep=[True])), codes) is None
    assert ip.select(completion(dict(keep=[codes[1]] * 2)), codes) is None
