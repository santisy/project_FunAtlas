"""Verify release checks, token scoring and the keyless two-tool workflow end to end."""

import asyncio
from dataclasses import replace
from hashlib import sha256
from itertools import permutations
from types import SimpleNamespace

import numpy as np
import pytest
from mcp import Client

from funatlas.studio import token_search as search
from funatlas.studio import token_vectors as tv
from funatlas.studio.evidence_search import Finder
from funatlas.studio.investigation_mcp import server
from funatlas.studio.reading_list import Browse, Collection, Selection
from funatlas.studio.revision_types import ReviewState
from tests.studio import test_evidence_brief as source

dataset = source.dataset
setup = source.setup
ARG = dict(query="Does an upgrade help after an offline break?", titles="genre_only", genre="idle")


@pytest.fixture
def tokens(setup, tmp_path, monkeypatch):
    # Use only synthetic basis vectors here. This does not grade retrieval.
    finder, _ = setup
    encoder = finder.lib.encoder
    monkeypatch.setattr(
        encoder, "tokenizer", SimpleNamespace(get_vocab_size=lambda: 256), raising=False
    )

    def fake(model, text, *, query=False):
        ids = [word % 256 for word in text.encode()[:4]]
        row = np.eye(1, tv.WIDTH, dtype=np.float32)
        return tv.Vectors(np.asarray(ids, dtype="<u4"), np.repeat(row, len(ids), axis=0), row[0])

    monkeypatch.setattr(tv, "features", fake)
    monkeypatch.setattr(search, "features", fake)
    path = tmp_path / "tokens"
    tv.build(path, finder.lib.pack, encoder, finder.matrix)
    return path


def test_feature_extraction():
    class Tokenizer:
        def encode(self, text):
            return SimpleNamespace(
                overflowing=False,
                ids=[0, 1, 2, 3],
                attention_mask=[1] * 4,
                offsets=[(0, 6), (7, 10), (10, 11), (11, 12)],
            )

    class Encoder:
        tokenizer = Tokenizer()
        session = SimpleNamespace(
            run=lambda names, items: [np.eye(4, tv.WIDTH, dtype=np.float32)[None, ...]]
        )

    data = tv.features(Encoder(), "cat!?", query=True)
    assert list(data.pieces) == [1] and data.rows.shape == (1, tv.WIDTH)
    assert data.rows[0, 1] == 1 and np.all(data.pooled[:4] == 0.5)
    with pytest.raises(ValueError):
        tv.features(Encoder(), "...??", query=True)


def test_index_identity_and_corruption(setup, tokens):
    finder, _ = setup
    pack = finder.lib.pack
    value = tv.load(tokens, pack, 256)
    assert not value.rows.flags.writeable and not value.offsets.flags.writeable
    with pytest.raises(FileExistsError):
        tv.build(tokens, pack, finder.lib.encoder, finder.matrix)
    with pytest.raises(ValueError):
        tv.build(tokens.with_name("wrong"), pack, finder.lib.encoder, -finder.matrix)
    assert not tokens.with_name("wrong").exists()
    link = tokens.with_name("other")
    link.symlink_to(tokens)
    with pytest.raises(ValueError):
        tv.load(link, pack, 256)
    with pytest.raises(ValueError):
        tv.load(tokens, replace(pack, revision="0" * 64), 256)
    with pytest.raises(ValueError):
        tv.load(tokens, pack, 1)
    raw = tokens.read_bytes()
    for body in (raw[:-1], raw + b"x", raw[:-2] + b"??"):
        tokens.write_bytes(body)
        with pytest.raises(ValueError):
            tv.load(tokens, pack, 256)
    for start in (len(tv._header(pack)), len(raw) - 36):
        data = bytearray(raw[:-32])
        data[start : start + 4] = bytes(4)
        tokens.write_bytes(data + sha256(data).digest())
        with pytest.raises(ValueError):
            tv.load(tokens, pack, 256)


def test_bounded_matrix_and_two_needs(monkeypatch):
    rng = np.random.default_rng(96)
    q = rng.normal(size=(17, 8)).astype("f")
    rows = rng.normal(size=(83, 8)).astype("f")
    starts = np.array([0, 4, 25, 26, 33, 37, 62])
    expected = np.stack([(a @ q.T).max(axis=0) for a in np.split(rows, starts[1:])])
    for budget in [1, 250, 2048, 8192]:
        monkeypatch.setattr(search, "_TEMP_LIMIT", budget)
        assert np.allclose(search.maxima(rows, starts, q), expected, rtol=0, atol=1e-5)
    with pytest.raises(ValueError):
        search.maxima(rows, np.array([0, 0]), q)
    with pytest.raises(ValueError):
        search.standard(np.array([np.nan]))
    for n in range(1, 12):
        for _ in range(6):
            a, b = rng.integers(0, 8, size=(2, n)).astype("d")
            order = search.assign([a, b], 200)
            available = set(range(n))
            assert sorted(order) == list(range(n))
            for i in range(0, n - 1, 2):
                x, y = order[i : i + 2]
                assert a[x] + b[y] == max(a[j] + b[k] for j, k in permutations(available, 2))
                available -= {x, y}


@pytest.mark.parametrize("method", ["hybrid", "token"])
def test_source_identity_and_project_revisions(setup, tokens, method):
    initial, _ = setup
    history = [ReviewState()]
    finder = Finder(replace(initial.lib, reviews=lambda: history[-1]), initial.matrix)
    ranker = search.TokenSearch(finder, tv.load(tokens, finder.lib.pack, 256))
    tool = Collection(finder, ranker)
    request = Browse(**ARG, method=method, size=96)
    shelf = tool.browse(request)
    assert shelf == tool.browse(request)
    assert 8 <= len(shelf.reports) <= 96
    picks = ["07", "00"]
    selection = Selection(request=request, identity=shelf.identity, picks=picks)
    info = tool.select(selection)
    assert not info.receipts
    assert [r.statement for r in info.observations] == [shelf.reports[c] for c in picks]
    assert not tool.select(selection.model_copy(update={"picks": []})).observations
    with pytest.raises(ValueError):
        tool.select(selection.model_copy(update={"picks": ["00", "00"]}))
    with pytest.raises(ValueError):
        tool.select(selection.model_copy(update={"picks": ["99"]}))
    with pytest.raises(ValueError):
        tool.select(selection.model_copy(update={"request": Browse(**ARG, size=24, method=method)}))
    history.append(ReviewState(excluded=[info.observations[0].key]))
    with pytest.raises(ValueError):
        tool.select(selection)
    current = tool.browse(request)
    assert info.observations[0].statement not in current.reports.values()
    assert current.eligible == shelf.eligible - 1
    history.append(ReviewState(excluded=list(finder.keys)))
    empty = tool.browse(request)
    assert not empty.reports and not empty.eligible
    with pytest.raises(ValueError):
        Collection(finder).browse(Browse(**ARG, method="token"))


def test_server_optional_method_and_bad_select(setup, tokens):
    finder, path = setup

    async def probe():
        async with Client(server(finder.lib, path, tokens=tokens)) as client:
            for method in ("token", "hybrid"):
                request = dict(**ARG, method=method)
                result = await client.call_tool("browse_player_reports", dict(request=request))
                assert not result.is_error
                page = result.structured_content
                selection = dict(identity=page["identity"], request=request, picks=["03", "01"])
                response = await client.call_tool(
                    "select_player_reports", dict(selection=selection)
                )
                assert not response.is_error
                obs = response.structured_content["observations"]
                assert obs[0]["statement"] == page["reports"]["03"]
                assert not response.structured_content["receipts"]
                for altered in (dict(selection, identity="f" * 64), dict(selection, picks=["88"])):
                    assert (
                        await client.call_tool("select_player_reports", dict(selection=altered))
                    ).is_error
        async with Client(server(finder.lib, path)) as client:
            result = await client.call_tool(
                "browse_player_reports", dict(request=dict(**ARG, method="token"))
            )
            assert result.is_error

    asyncio.run(probe())


def test_only_reuse_verified_selection_and_survive_eviction(setup):
    from funatlas.studio.reading_list import conventional

    initial, _ = setup
    history = [ReviewState(revision="initial")]
    calls = []

    def rank(inv, plan, limit):
        calls.append((inv.question.query, limit))
        return conventional(inv, plan, limit)

    finder = Finder(replace(initial.lib, reviews=lambda: history[-1]), initial.matrix)
    tool = Collection(finder, rank)
    request = Browse(**ARG, method="token")
    first = tool.browse(request)
    selection = Selection(request=request, identity=first.identity, picks=["03"])
    found = tool.select(selection)
    assert len(calls) == 1
    assert request.query not in repr(tool._last)
    assert found.observations[0].statement not in repr(tool._last)
    # The client can mutate its own return value. Only a digest and an order are retained.
    first.reports["03"] = "Never accept this edit."
    assert tool.select(selection) == found
    changed = request.model_copy(update={"size": 96})
    with pytest.raises(ValueError):
        tool.select(selection.model_copy(update={"request": changed}))
    assert len(calls) == 2
    assert tool.select(selection) == found
    assert len(calls) == 2
    tool.browse(changed)
    assert tool.select(selection) == found
    assert len(calls) == 4
    assert Collection(finder, rank).select(selection) == found
    history.append(ReviewState(revision="after-review"))
    with pytest.raises(ValueError):
        tool.select(selection)
    assert tool.browse(request).identity != first.identity


def test_review_change_mid_selection_is_never_returned(setup):
    from funatlas.studio import reading_list

    initial, _ = setup
    states = [ReviewState()]

    def snapshot():
        value = states[0]
        if len(states) > 1:
            states.pop(0)
        return value

    finder = Finder(replace(initial.lib, reviews=snapshot), initial.matrix)
    tool = Collection(finder)
    request = Browse(**ARG)
    first = tool.browse(request)
    choice = Selection(request=request, identity=first.identity, picks=["03"])
    states.append(ReviewState(revision="different-source-set"))
    with pytest.raises(ValueError, match="Project exclusions changed"):
        tool.select(choice)
    states[0] = ReviewState()
    assert tool._last is not None
    tool._last = replace(tool._last, order=tuple(reversed(tool._last.order)))
    with pytest.raises(ValueError, match="latest list identity"):
        tool.select(choice)
    assert reading_list.Collection(finder).browse(request) == first
