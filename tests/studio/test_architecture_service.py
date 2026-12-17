"""The experimental MCP profile must work locally and preserve the provider boundary."""

import asyncio
import json
from dataclasses import replace

import pytest
from mcp import Client
from pydantic import ValidationError

from funatlas.flash import request_digest
from funatlas.studio import investigation_mcp as transport
from funatlas.studio import investigation_service as live
from funatlas.studio.revision_types import ReviewState
from tests.studio import test_handbook_research as source

dataset = source.dataset
setup = source.setup
QUESTION = dict(query="How do players choose upgrades after time offline?", genre="idle")
CLAUSE = dict(clause="choose upgrades", alternate="buy upgrades after returning")
CLIENT = dict(QUESTION, focus=dict(mode="account", needs=[CLAUSE]))


class Reader:
    def __init__(self, problem=None, service=None):
        self.bodies = []
        self.problem = problem
        self.service = service

    def __call__(self, stage, body):
        data = json.loads(body["messages"][1]["content"])
        self.bodies.append((stage, data))
        if self.service:
            self.service()
        if stage == "investigate-plan":
            val = dict(
                mode="account",
                first=CLAUSE["clause"],
                second=None,
                one=CLAUSE["alternate"],
                two=None,
            )
        elif stage == "investigate-read":
            code = int(next(iter(data["reports"])))
            val = dict(
                keep=[code], status="partial", gap="spending when resuming a game", alternative=None
            )
        else:
            assert stage == "investigate-select"
            val = dict(keep=[int(next(iter(data["candidates"])))])
        reply = source.completion(
            {} if self.problem == "malformed" else val, input_sha256=request_digest(body)
        )
        return (
            reply.model_copy(update={"fingerprint": None}) if self.problem == "invalid" else reply
        )


def test_literal_and_constraints(setup):
    finder, _ = setup
    for spec, by in [(QUESTION, "literal"), (CLIENT, "client")]:
        result = live.investigate(finder, live.Request(**spec))
        assert result.planned_by == by
        assert result.route == "literal" and result.first_read == "not_run"
        assert result.evidence.inspected_by_selector == 0 and not result.evidence.receipts
        assert len(result.evidence.observations) == 8
        assert all(set(k.ranks) == {"first"} for k in result.evidence.observations)
    for edit in [
        dict(query="..."),
        dict(focus=dict(mode="design", needs=[CLAUSE])),
        dict(focus=dict(mode="account", needs=[CLAUSE, CLAUSE])),
        dict(focus=dict(mode="account", needs=[dict(CLAUSE, clause="before bedtime")])),
    ]:
        with pytest.raises(ValidationError):
            live.Request(**{**QUESTION, **edit})


@pytest.mark.parametrize("route", ["hybrid", "follow", "pages", "views"])
def test_bound_reader(setup, tmp_path, route):
    finder, _ = setup
    reader = Reader()
    shelf = source.mounted(finder, tmp_path)
    t = live.investigate(finder, live.Request(**QUESTION), route=route, shelf=shelf, call=reader)
    assert t.evidence.inspected_by_selector == 24
    assert len(t.evidence.receipts) == 3
    assert t.clauses == [CLAUSE["clause"]]
    assert t.second_search == [
        CLAUSE["alternate"] if route == "hybrid" else "spending when resuming a game"
    ]
    assert bool(t.pages_visited) == bool(t.handbook) == (route in ("pages", "views"))
    assert all(
        r.statement == finder.lib.pack.notes[r.key].statement for r in t.evidence.observations
    )
    assert len(set(r.document for r in t.evidence.observations)) == 8
    assert not t.evidence.limitations
    assert t.first_read == "partial"
    assert t.evidence.inspect_evidence.keys == [r.key for r in t.evidence.observations]
    assert t.planned_by == "provider"


def test_refuse_changed_scope_and_invalid_responses(setup):
    finder, _ = setup
    request = live.Request(**CLIENT)
    with pytest.raises(RuntimeError, match="verify"):
        live.investigate(finder, request, call=Reader("invalid"))
    with pytest.raises(ValueError, match="verified handbook"):
        live.investigate(finder, request, route="views")
    with pytest.raises(ValueError, match="second reading"):
        live.investigate(finder, request, route="follow")
    reader = Reader()
    with pytest.raises(ValueError, match="Unsupported"):
        live.investigate(finder, request, call=reader, route="invalid")
    assert not reader.bodies
    t = live.investigate(finder, live.Request(**QUESTION), call=Reader("malformed"))
    assert t.first_read == "error" and len(t.evidence.limitations) == 4
    assert t.clauses == [QUESTION["query"]]
    state = [ReviewState()]
    guarded = live.Finder(replace(finder.lib, reviews=lambda: state[0]), finder.matrix)
    flip = Reader(service=lambda: state.__setitem__(0, ReviewState(revision="other")))
    with pytest.raises(ValueError, match="changed"):
        live.investigate(guarded, request, call=flip)
    assert len(flip.bodies) == 1


def test_empty_scope_no_charge(setup):
    finder, _ = setup
    reader = Reader()
    limited = live.Finder(
        replace(finder.lib, reviews=lambda: ReviewState(excluded=finder.keys)), finder.matrix
    )
    result = live.investigate(limited, live.Request(**QUESTION), call=reader)
    assert not result.evidence.observations and not reader.bodies
    assert result.evidence.limitations and result.evidence.inspect_evidence is None


def test_mcp_separates_local_and_paid_capabilities(setup, tmp_path):
    finder, path = setup

    async def run():
        async with Client(transport.server(finder.lib, path)) as client:
            tools = {t.name: t.annotations for t in (await client.list_tools()).tools}
            assert tools["locate_player_reports"].read_only_hint
            assert "investigate_player_reports" not in tools
            res = await client.call_tool("locate_player_reports", dict(request=CLIENT))
            assert not res.is_error and res.structured_content["route"] == "literal"
        reader = Reader()
        async with Client(transport.server(finder.lib, path, call=reader)) as client:
            tools = {t.name: t.annotations for t in (await client.list_tools()).tools}
            assert not tools["investigate_player_reports"].read_only_hint
            for data in (dict(request=CLIENT, extra=True), dict(request=dict(CLIENT, extra=True))):
                res = await client.call_tool("investigate_player_reports", data)
                assert res.is_error
            assert not reader.bodies
            res = await client.call_tool("investigate_player_reports", dict(request=CLIENT))
            assert not res.is_error and len(reader.bodies) == 2
            assert res.structured_content["planned_by"] == "client"
        shelf = source.mounted(finder, tmp_path)
        service = transport.server(
            finder.lib,
            path,
            call=reader,
            route="views",
            book=tmp_path / "notes.json",
            vectors=tmp_path / "book.f32",
            revision=shelf.revision,
        )
        async with Client(service) as client:
            res = await client.call_tool("investigate_player_reports", dict(request=CLIENT))
            assert not res.is_error and res.structured_content["handbook"] == shelf.revision
        with pytest.raises(ValueError):
            transport.server(finder.lib, path, book=path)
        with pytest.raises(ValueError):
            transport.server(finder.lib, path, route="pages", call=reader)

    asyncio.run(run())


def test_explicit_genre_preserves_all_scope_restrictions(setup, tmp_path, monkeypatch):
    finder, _ = setup
    blocked = next(
        k for k in finder.keys if finder.lib.pack.genres[finder.lib.pack.apps[k]] == "idle"
    )
    wrong = next(
        finder.lib.pack.apps[k]
        for k in finder.keys
        if finder.lib.pack.genres[finder.lib.pack.apps[k]] == "puzzle"
    )
    monkeypatch.setattr(type(finder.lib.pack.names), "match", lambda self, query: [wrong])
    active = live.Finder(
        replace(finder.lib, reviews=lambda: ReviewState(excluded=[blocked])), finder.matrix
    )
    reader = Reader()
    with pytest.raises(ValueError):
        live.investigate(active, live.Request(**QUESTION), call=reader)
    assert not reader.bodies
    book = source.mounted(active, tmp_path)
    request = live.Request(**CLIENT, channel="review", titles="genre_only")
    result = live.investigate(active, request, route="pages", shelf=book, call=reader)
    assert (
        result.eligible
        == sum(genre == "idle" and channel == "review" for _, genre, channel in active.entries) - 1
    )
    assert not result.evidence.apps
    assert result.titles == "genre_only"
    assert result.evidence.genre == "idle"
    assert result.evidence.observations
    assert all(
        o.channel == "review" and o.genre == "idle" and o.key != blocked
        for o in result.evidence.observations
    )
    assert all(data["question"] == QUESTION["query"] for _, data in reader.bodies)
    with pytest.raises(ValidationError):
        live.Request(**CLIENT, app=wrong, titles="genre_only")
    with pytest.raises(ValidationError):
        live.Request(query="What if?", titles="genre_only")
