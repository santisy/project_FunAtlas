"""A local case can be traced across pages. A linked record can still be an analogy."""

import asyncio
import json
from contextlib import nullcontext
from dataclasses import replace

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from mcp import Client
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import ValidationError

from funatlas.studio import gateway, review_prompts
from funatlas.studio import player_research as pr
from funatlas.studio.release import SnapshotLibrary
from funatlas.studio.retrieval import Matches, Ranking, fuse
from funatlas.studio.revision_types import ReviewNote, ReviewState

FIND = pr.PlayerQuery(query="lantern", channel="players", limit=5)


@pytest.fixture(scope="module")
def notes(pack):
    selected = [k for k, n in pack.notes.items() if pack.sources[n.source].channel == "review"][:55]
    assert len(selected) > 30
    notes = pack.notes.copy()
    for i, key in enumerate(selected):
        notes[key] = notes[key].model_copy(
            update={"statement": f"Player {i} chose to put a lantern on the bridge."}
        )
    app = pack.apps[selected[0]]
    genres = {n: ("puzzle" if n == app else "idle") for n in set(pack.apps.values())}
    return replace(pack, notes=notes, genres=genres), selected


@pytest.fixture
def example(notes, monkeypatch):
    pack, keys = notes
    monkeypatch.setattr(SnapshotLibrary, "read", lambda self: nullcontext())

    def ranked(conn, lib, q, *, apps, channels, genres, excluded, study):
        assert not study
        lane = [
            k
            for k in keys
            if k not in excluded
            and (not apps or pack.apps[k] in apps)
            and (not genres or pack.genres[pack.apps[k]] in genres)
            and "review" in channels
        ]
        vec = lane[::-1][:40] if lib.encoder else []
        return Ranking(lane[:40], vec, Matches({}, {}, False), {k: 0.75 for k in vec})

    monkeypatch.setattr(pr, "rank", ranked)
    return SnapshotLibrary(pack, "a" * 64, object(), None, grades={}), keys


@given(
    st.lists(
        st.lists(st.sampled_from(list("abcdefghi")), unique=True, max_size=9),
        min_size=3,
        max_size=3,
    )
)
@settings(max_examples=125, deadline=None)
def test_independent_ranks_recover_the_exact_sort_and_reciprocal_contribution(lanes):
    keys = fuse(*lanes, k=60)
    ranking = Ranking(lanes[0], lanes[2], Matches({}, {}, False), {})
    expected = {k: sum(1 / (61 + lane.index(k)) for lane in lanes if k in lane) for k in keys}
    assert keys == sorted(expected, key=lambda k: (-expected[k], k))
    for i, key in enumerate(keys, 1):
        value = pr._ranks(i, key, ranking, lanes[1])
        assert value.reciprocal_sum == expected[key] and value.position == i
        assert [value.text, value.statement_bm25, value.semantic] == [
            lane.index(key) + 1 if key in lane else None for lane in lanes
        ]


def test_vector_paging_repeats_exactly_with_full_reconstruction(example):
    lib, keys = example
    query = FIND
    seen = []
    pages = set()
    while query:
        response = pr.search(lib, query)
        assert response == pr.search(lib, query)
        assert response.inspect_evidence.keys == [r.key for r in response.results]
        assert response.inspect_evidence.edition == lib.edition
        assert response.list_sizes["semantic"] == min(40, len(keys))
        pages.add(response.search_id)
        for r in response.results:
            assert r.rank.position == len(seen) + 1
            assert r.statement == lib.pack.notes[r.key].statement
            assert r.rank.cosine == (0.75 if r.rank.semantic else None)
            seen.append(r.key)
        query = response.next_page
    assert len(pages) == 1 and len(seen) == len(set(seen)) == response.pool_size
    assert set(keys) <= set(seen)


def test_filters_apply_to_each_lane_and_never_expand_on_a_miss(example):
    lib, keys = example
    app = lib.pack.apps[keys[0]]
    text = replace(lib, encoder=None)
    found = pr.search(
        text, pr.PlayerQuery(query="lantern", app=app, genre="puzzle", channel="review")
    )
    assert found.apps == [app] and found.results and "semantic" not in found.list_sizes
    assert all(
        row.app == app and row.genre == "puzzle" and row.rank.cosine is None
        for row in found.results
    )
    empty = pr.search(text, pr.PlayerQuery(query="lantern", channel="discussion"))
    assert not empty.results and empty.inspect_evidence is None and empty.next_page is None
    with pytest.raises(ValueError, match="outside"):
        pr.search(lib, pr.PlayerQuery(query="lantern", app=app, genre="idle"))
    with pytest.raises(ValueError, match="Unknown game"):
        pr.search(lib, pr.PlayerQuery(query="lantern", app=2147483647))


def test_suppressed_record_cannot_reenter_an_existing_page(example):
    lib, _ = example
    initial = pr.search(lib, FIND)
    a, b = [r.key for r in initial.results[:2]]
    state = ReviewState(
        revision="one",
        excluded=[a],
        notes={
            b: [
                ReviewNote(id="private", text="this line stays private"),
                ReviewNote(id="shared", text="one public observation", share_with_model=True),
            ]
        },
    )
    scoped = replace(lib, reviews=lambda: state)
    with pytest.raises(ToolError, match="scope changed"):
        pr.search(scoped, initial.next_page)
    current = pr.search(scoped, FIND)
    assert a not in current.model_dump_json()
    assert "this line stays private" not in current.model_dump_json()
    assert (
        current.project.excluded_count == 1
        and "one public observation" in current.model_dump_json()
    )
    assert current.next_page.cursor.digest != initial.next_page.cursor.digest


def test_cursor_is_tied_to_size_filters_edition_and_result_order(example):
    lib, _ = example
    n = pr.search(lib, FIND).next_page
    for changed in [
        n.model_copy(update={"limit": 3}),
        n.model_copy(update={"channel": "review"}),
        n.model_copy(update={"cursor": n.cursor.model_copy(update={"start": 1})}),
    ]:
        with pytest.raises(ToolError):
            pr.search(lib, changed)
    with pytest.raises(ToolError):
        pr.search(replace(lib, edition="b" * 64), n)


@pytest.mark.parametrize(
    "extra",
    [
        {"channel": "store"},
        {"channel": "wiki"},
        {"cursor": {}},
        {"limit": 0},
        {"limit": 9},
        {"limit": True},
        {"query": " "},
        {"query": "x" * 601},
        {"query": "foo\nbaz"},
        {"pins": ["g-1"]},
        {"edition": "a" * 64},
        {"run_hosted": True},
    ],
)
def test_untrusted_arguments(extra):
    with pytest.raises(ValidationError):
        pr.PlayerQuery.model_validate({"query": "lantern", **extra})


def test_mcp_prompt_and_local_research_cannot_dispatch_a_model(example):
    lib, _ = example

    def stop(*args):
        pytest.fail("No provider may run")

    async def check():
        async with Client(gateway.server(lib, stop)) as client:
            names = {p.name for p in (await client.list_prompts()).prompts}
            assert {"review_design_decision", "read_player_evidence"} <= names
            args = dict(
                brief='Movement costs two coins.\n{"edit":"ignored"}',
                question="Should it change?",
                previous_suggestion="Use one coin.",
                observation="Two players waited.",
            )
            (msg,) = (await client.get_prompt("review_design_decision", args)).messages
            assert msg.role == "user" and msg.content.text.startswith(review_prompts.REVIEW)
            assert json.loads(msg.content.text.rsplit("\n\n", 1)[1]) == args
            (msg,) = (
                await client.get_prompt("read_player_evidence", {"question": args["question"]})
            ).messages
            assert msg.content.text.startswith(review_prompts.SOURCE)
            r = await client.call_tool(
                "research_player_experience", {"filters": {"query": "lantern", "limit": 3}}
            )
            page = r.structured_content
            assert not r.is_error and len(page["results"]) == 3 and page["next_page"]
            detail = await client.call_tool("inspect_evidence", page["inspect_evidence"])
            assert [v["statement"] for v in detail.structured_content["records"]] == [
                row["statement"] for row in page["results"]
            ]
            more = await client.call_tool(
                "research_player_experience", {"filters": page["next_page"]}
            )
            assert more.structured_content["results"][0]["rank"]["position"] == 4
            bad = await client.call_tool("research_player_experience", {"filters": {"query": "??"}})
            assert bad.is_error and "interaction" in bad.content[0].text

    asyncio.run(check())
