"""Replay the source filter and provenance handoff used by the independent makers."""

import asyncio
from dataclasses import replace

import pytest
from mcp import Client
from pydantic import ValidationError

from funatlas.studio.channel_search import EvidenceQuery, search, with_inspection
from funatlas.studio.design_evidence import channel_of
from funatlas.studio.design_mcp import server
from funatlas.studio.fieldwork import EXPANDED, expanded_pack
from funatlas.studio.revision_types import ReviewState
from funatlas.studio.view_assessments import ViewFilter, assessed_views, assessments


@pytest.mark.parametrize(
    "case",
    [
        {"channel": "players", "operator": "refund"},
        {"channel": "wiki", "kind": "change"},
        {"channel": "review", "kind": "lead"},
        {"channel": "store", "kind": "rule"},
        {"channel": "reviews"},
    ],
)
def test_conflicting_scope_never_falls_back_to_all_sources(case):
    with pytest.raises(ValidationError):
        EvidenceQuery.model_validate(case)


@pytest.mark.db
def test_large_lists_get_per_request_plans_only_inside_a_read(library):
    from tests.studio.test_v4_dialogue_genres import partition

    lib = replace(library, pack=partition(library.pack))
    with lib.pool.connection() as conn:
        default = conn.execute("SHOW plan_cache_mode").fetchone()
    with lib.read() as conn:
        assert (
            conn.execute("SHOW plan_cache_mode").fetchone()["plan_cache_mode"]
            == "force_custom_plan"
        )
        assert conn.execute("SHOW statement_timeout").fetchone()["statement_timeout"] == "5s"
        assert (
            conn.execute("SHOW transaction_read_only").fetchone()["transaction_read_only"] == "on"
        )
    with lib.pool.connection() as conn:
        assert conn.execute("SHOW plan_cache_mode").fetchone() == default


@pytest.mark.db
def test_mcp_channel_queries_offer_inspection_without_guessing_keys(library):
    from tests.studio.test_v4_dialogue_genres import partition

    pack = partition(library.pack)
    lib = replace(library, pack=pack)

    async def run():
        async with Client(server(lib, None)) as client:
            for channel in ("players", "announcement", "review", "store", "wiki"):
                page = await client.call_tool(
                    "find_examples", {"filters": {"channel": channel, "limit": 16}}
                )
                assert not page.is_error
                rows = page.structured_content["results"]
                request = page.structured_content["inspect_evidence"]
                if not rows:
                    assert request is None and channel == "wiki"
                    continue
                assert request["keys"] == [r["key"] for r in rows[:8]]
                found = await client.call_tool("inspect_evidence", request)
                assert not found.is_error
                channels = {row["source"] for row in found.structured_content["records"]}
                assert channels == {"review" if channel == "players" else channel}
            missing = await client.call_tool("inspect_evidence", {"edition": lib.edition})
            assert missing.is_error and "keys" in missing.content[0].text

    asyncio.run(run())


@pytest.mark.db
def test_channel_anchoring_excludes_private_keys_and_respects_genre_and_named_game(library):
    from tests.studio.test_v4_dialogue_genres import partition

    lib = replace(library, pack=partition(library.pack))
    filters = EvidenceQuery(channel="players", query="card", genre="deckbuilder", limit=6)
    matched = search(lib, filters)
    assert matched.exact_count and matched.status == "matches"
    assert all(
        c.genre == "deckbuilder" and channel_of(lib.pack, c.key) == "review"
        for c in matched.results
    )
    target = matched.results[0]
    private = replace(lib, reviews=lambda: ReviewState(excluded=[target.key]))
    result = search(private, EvidenceQuery(app=target.app, channel="players", genre="deckbuilder"))
    assert all(r.app == target.app and r.key != target.key for r in result.results)
    assert result.project and result.project.excluded_count == 1
    unsupported = search(lib, EvidenceQuery(channel="discussion", query="noexactword"))
    assert (
        unsupported.status == "uncovered" and with_inspection(unsupported).inspect_evidence is None
    )
    with pytest.raises(ValueError, match="vector edition"):
        search(lib, filters.model_copy(update={"match": "semantic"}))
    with pytest.raises(ValueError, match="without a game"):
        search(lib, filters.model_copy(update={"across_genres": True}))


@pytest.mark.db
@pytest.mark.model
def test_semantic_channels_cannot_pull_other_sources(encoded):
    from tests.studio.test_v4_dialogue_genres import partition

    full, _ = encoded
    lib = replace(full, pack=partition(full.pack))
    for channel in ("announcement", "review", "store"):
        page = search(
            lib,
            EvidenceQuery(channel=channel, query="card draw", match="semantic", across_genres=True),
        )
        assert page.status == "neighbors" and not page.exact_count
        assert all(channel_of(lib.pack, r.key) == channel for r in page.results)


def test_disagreement_filter_lives_outside_the_historical_comparison_index():
    pack = expanded_pack()
    assert pack.plan.pack == EXPANDED and len(pack.views) == len(assessments()) == 35
    for scope, n in [("agreed", 21), ("disputed", 14)]:
        query = ViewFilter(assessment=scope, limit=6)
        page = assessed_views(pack, pack.revision, query)
        assert page.total == n and page.next_offset == 6
        assert len(page.comparisons) == len(page.assessments) == 6
        for pair, assessment in zip(page.comparisons, page.assessments, strict=True):
            assert assessment.positive == pair.positive.key
            assert assessment.negative == pair.negative.key
            assert assessment.masked_pass == (scope == "agreed")
        hidden = page.assessments[0].positive
        revised = assessed_views(pack, pack.revision, query, excluded=(hidden,))
        assert revised.total == n - 1 and hidden not in revised.model_dump_json()
    assert len(pack.views) == 35
