"""A shared game ID is a filter. A shared interaction needs more than a filter."""

from dataclasses import replace
from hashlib import sha256
from types import SimpleNamespace

import numpy as np
import pytest
from pydantic import ValidationError

from funatlas.studio import case_index as index
from funatlas.studio import case_search as service
from funatlas.studio.case_catalog import Catalog, Labels, Request
from funatlas.studio.case_rank import Candidate, Scored, choose
from funatlas.studio.evidence_search import Finder
from funatlas.studio.revision_types import ReviewState
from tests.studio import test_evidence_brief as sample

dataset = sample.dataset
setup = sample.setup
TOPIC = "upgrades after time offline"


@pytest.fixture()
def search(setup, tmp_path, monkeypatch):
    finder, _ = setup
    p = finder.lib.pack
    path = tmp_path / "changes"
    index.build(path, p, finder.lib.encoder)
    updates = index.load(path, p)

    def encoded(encoder, text, *, query):
        assert query
        return SimpleNamespace(pooled=np.array(encoder.query(text), dtype=np.float32))

    monkeypatch.setattr(service, "features", encoded)
    return service.CaseSearch(finder, updates), updates, path


def test_real_catalog_and_key_scope(search):
    engine, _, _ = search
    report = engine.search(Request(query=TOPIC))
    assert 0 < len(report.results) == min(report.eligible_games, 4)
    assert len({row.player.app for row in report.results}) == len(report.results)
    assert report.eligible_pairs >= report.eligible_games > 0
    for row in report.results:
        assert row.search_tag == "untagged"
        assert row.player.app == row.announcement.app
        assert row.player_channel in ("review", "discussion")
        assert (row.publication == "unverified") == (row.gap_seconds is None)
        for pin in (row.player, row.announcement):
            request = Request(query=TOPIC, key=pin.key, genre=pin.genre, app=pin.app)
            (one,) = engine.search(request).results
            assert pin in (one.player, one.announcement)
            with pytest.raises(ValueError, match="another game"):
                engine.search(request.model_copy(update={"app": pin.app + 1}))
            with pytest.raises(ValueError, match="genre"):
                engine.search(request.model_copy(update={"genre": "tabletop"}))
    with pytest.raises(ValueError, match="Unknown"):
        engine.search(Request(query=TOPIC, app=9876500))
    with pytest.raises(ValueError, match="Pin"):
        engine.search(Request(query=TOPIC, key="missing"))
    for bad in (
        {"query": "??"},
        {"limit": True},
        {"limit": 5},
        {"review_timing": "earlier", "channel": "discussion"},
    ):
        with pytest.raises(ValidationError):
            Request(**{"query": TOPIC, **bad})


def test_offline_index_pinning_and_integrity(search, tmp_path):
    engine, updates, path = search
    p = engine.catalog.pack
    original = path.read_bytes()
    assert not updates.rows.flags.writeable
    with pytest.raises(FileExistsError):
        index.build(path, p, engine.finder.lib.encoder)
    with pytest.raises(ValueError, match="matching"):
        service.CaseSearch(engine.finder, replace(updates, revision="1" * 64))
    with pytest.raises(ValueError):
        index.load(path, replace(p, revision="a" * 64))
    key = updates.keys[0]
    changed = p.notes[key].model_copy(update={"statement": "altered"})
    with pytest.raises(ValueError):
        index.load(path, replace(p, notes={**p.notes, key: changed}))
    link = tmp_path / "link"
    link.symlink_to(path)
    with pytest.raises(ValueError):
        index.load(link, p)
    for damaged in (original[:-1], b"X" + original[1:], original[:-1] + bytes([original[-1] ^ 1])):
        path.write_bytes(damaged)
        with pytest.raises(ValueError):
            index.load(path, p)


def test_timing_never_relaxes(search):
    engine, _, _ = search
    catalog = engine.catalog
    for when in ("earlier", "later"):
        matches = catalog.eligible(Request(query=TOPIC, review_timing=when), ReviewState())
        assert matches == [
            v
            for v in catalog.pairs
            if v.timing is not None and ((v.timing < 0) == (when == "earlier"))
        ]
        for candidate in matches:
            result = engine.render(candidate)
            assert result.publication == when and result.gap_seconds == abs(candidate.timing)
            assert result.player_channel == "review"


def test_optional_labels_do_not_invent_sources(search, tmp_path):
    engine, updates, _ = search
    c = engine.catalog.pairs[0]
    a = (c.change, c.player)
    tags = Labels(dataset=engine.catalog.pack.revision, procedure="d" * 64, operations=(a,))
    path = tmp_path / "tags.json"
    path.write_text(tags.model_dump_json())
    assert Labels.load(path, sha256(path.read_bytes()).hexdigest()) == tags
    with pytest.raises(ValueError, match="digest"):
        Labels.load(path, "c" * 64)
    for change in (
        dict(operations=((c.player, c.change),)),
        dict(nearby=(a,)),
        dict(dataset="1" * 64),
    ):
        with pytest.raises(ValueError):
            Catalog(engine.finder, tags.model_copy(update=change))
    with pytest.raises(ValueError, match="requires"):
        engine.search(Request(query=TOPIC), method="operation")
    tagged = service.CaseSearch(engine.finder, updates, tags)
    (only,) = tagged.search(Request(query=TOPIC), method="operation").results
    assert (only.announcement.key, only.player.key) == a and only.search_tag == "operation"
    assert tagged.search(Request(query=TOPIC), method="mixed").results[0] == only


def test_exclusions_rechecked_before_disclosure(search):
    engine, updates, _ = search
    c = engine.catalog.pairs[0]
    current = [ReviewState()]
    lib = replace(engine.finder.lib, reviews=lambda: current[-1])
    checked = service.CaseSearch(Finder(lib, engine.finder.matrix), updates)
    for key in (c.player, c.change):
        request = Request(query=TOPIC, key=key)
        current.append(ReviewState(revision="on"))
        assert checked.search(request).results
        current.append(ReviewState(revision="off", excluded=[key]))
        assert checked.search(request).eligible_pairs == 0
        assert not checked.search(request).results
    states = iter([ReviewState(), ReviewState(revision="new")])
    new = replace(lib, reviews=lambda: next(states))
    with pytest.raises(ValueError, match="changed"):
        service.CaseSearch(Finder(new, engine.finder.matrix), updates).search(Request(query=TOPIC))


def test_strict_prefix_never_spends_two_slots_on_one_game():
    a = Scored(Candidate("a", "b", None), 1, 99, -50)
    b = Scored(Candidate("a", "c", None, "operation"), 1, 8, 52)
    c = Scored(Candidate("d", "e", None, "operation"), 2, 6, 1)
    d = Scored(Candidate("f", "g", None), 3, 77, 0)
    rows = [a, b, c, d]
    assert choose(rows, "independent", 4) == [a.case, d.case, c.case]
    assert choose(rows, "joint", 4) == [d.case, b.case, c.case]
    assert choose(rows, "operation", 4) == [b.case, c.case]
    assert choose(rows, "mixed", 4) == [b.case, c.case, d.case]
    assert choose(rows, "mixed", 2) == [b.case, d.case]


def test_optional_mcp_exposes_one_provenance_action(search, setup):
    import asyncio

    from mcp import Client

    from funatlas.studio import case_mcp, investigation_mcp

    finder, path = setup
    engine, updates, _ = search
    server = investigation_mcp.server(finder.lib, path)
    tags = Labels(dataset=finder.lib.pack.revision, procedure="2" * 64, operations=())
    with pytest.raises(ValueError, match="unverified"):
        case_mcp.register(server, service.CaseSearch(finder, updates, tags))
    case_mcp.register(server, engine)

    async def run():
        async with Client(server) as client:
            tools = {t.name: t for t in (await client.list_tools()).tools}
            tool = "find_change_examples"
            assert tools[tool].annotations.read_only_hint
            assert not tools[tool].annotations.open_world_hint
            valid = {"request": {"query": TOPIC, "limit": 2}}
            outcome = (await client.call_tool(tool, valid)).structured_content
            assert 0 < len(outcome["results"]) <= 2
            keys = [
                case[role]["key"]
                for case in outcome["results"]
                for role in ("announcement", "player")
            ]
            assert outcome["inspect_evidence"] == dict(edition=finder.lib.edition, keys=keys)
            invalid = [
                dict(request={"query": TOPIC, "app": 98765432}),
                {**valid, "unexpected": 1},
                dict(request={"query": TOPIC, "limit": 9}),
            ]
            for bad in invalid:
                assert (await client.call_tool(tool, bad)).is_error

    asyncio.run(run())
