"""Exercise the optional page compiler with synthetic passages and recorded call shapes only."""

import asyncio
import json
from collections import Counter
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

import pytest
from mcp import Client
from pydantic import ValidationError

from funatlas.flash import Completion, Usage, request_digest
from funatlas.studio import gateway
from funatlas.studio import mechanism_library as library
from funatlas.studio.design_evidence import Scope
from funatlas.studio.engine import Call, Receipt
from funatlas.studio.mechanism_pages import Page, compile_page, expand, validate_page
from funatlas.studio.pack import Pack
from funatlas.studio.records import Experience, ViewLink
from funatlas.studio.release import SnapshotLibrary
from funatlas.studio.revision_types import ReviewNote, ReviewState
from funatlas.studio.sources import Discussion

TITLE = "Lantern preview"
QUESTION = "What would change in route confidence if you varied the preview?"
FIRST = {"id": 0, "cue": "checking the lantern preview", "outcome": "chose the longer path"}
SECOND = {"id": 1, "cue": "the lantern preview", "outcome": "missed a turn"}
THIRD = {"id": 2, "cue": "the lantern preview twice", "outcome": "marked the main path"}
SCOPE = Scope(apps=[], channels=["review", "discussion"], unresolved=[], excluded_pins=[])


@pytest.fixture
def accounts(pack: Pack) -> tuple[Pack, list[str]]:
    """Keep the real source structure. Supply test-only observations and a contrast pair."""
    players = [k for k, n in pack.notes.items() if pack.sources[n.source].channel == "review"]
    app = Counter(pack.apps[k] for k in players).most_common(1)[0][0]
    a, b = [k for k in players if pack.apps[k] == app][:2]
    c = next(k for k in players if pack.apps[k] != app)
    notes = pack.notes.copy()
    for key, statement, stance in [
        (a, "After checking the lantern preview, one player chose the longer path.", "positive"),
        (b, "Another found the lantern preview distracting and missed a turn.", "negative"),
        (c, "One player used the lantern preview twice and marked the main path.", "neutral"),
    ]:
        exp = Experience.model_validate(
            {"mechanic": TITLE, "stance": stance, "review": "model-checked"}
        )
        notes[key] = notes[key].model_copy(update={"statement": statement, "experience": exp})
    sources = pack.sources.copy()
    source = sources[notes[c].source]
    post = Discussion(site="itch", post="1", thread="test", build="demo_or_prototype")
    sources[source.key] = source.model_copy(
        update={"channel": "discussion", "updated": None, "discussion": post}
    )
    return replace(
        pack,
        notes=notes,
        sources=sources,
        genres={app: "puzzle", pack.apps[c]: "arcade"},
        views=(ViewLink(mechanic=TITLE, positive=a, negative=b),),
    ), [a, b, c]


def reply(value: dict[str, Any], sent: list[dict[str, Any]] | None = None) -> Call:
    def call(stage: str, body: dict[str, Any]) -> Completion:
        assert stage == "compile-page"
        if sent is not None:
            sent.append(json.loads(body["messages"][1]["content"]))
        return Completion(
            input_sha256=request_digest(body),
            requested_at=datetime(2025, 1, 1, tzinfo=UTC),
            model="stub",
            fingerprint=None,
            ms=1,
            finish="stop",
            usage=Usage(prompt_tokens=10, completion_tokens=20),
            content=json.dumps(value),
        )

    return call


def never(stage: str, body: dict[str, Any]) -> Completion:
    raise AssertionError("An empty or invalid source window cannot call the model")


@pytest.fixture
def page(accounts: tuple[Pack, list[str]]) -> Page:
    pack, keys = accounts
    call = reply({"entries": [FIRST, SECOND, THIRD], "question": QUESTION})
    receipts: list[Receipt] = []
    result = compile_page(pack, call, receipts, TITLE, keys)
    assert len(receipts) == 1 and receipts[0].stage == "compile-page"
    return result


def test_bound_page_round_trip(accounts: tuple[Pack, list[str]], page: Page) -> None:
    pack, keys = accounts
    assert page.title == TITLE and page.question == QUESTION
    assert page.edition == pack.revision and page.revision != page.edition
    assert [e.key for e in page.entries] == keys
    assert page.contrasts == pack.views
    assert page.entries[-1].build == "demo_or_prototype"
    for entry in page.entries:
        note = pack.notes[entry.key]
        assert entry.statement == note.statement and entry.limit == note.limit
        assert entry.digest == note.digest and entry.source_span == note.span
        assert entry.experience == note.experience
        assert entry.cue in note.statement and entry.outcome in note.statement
        assert {v.topic for v in page.links if entry.key in v.keys} == set(note.topics)
    assert all(v.title == pack.topics[v.topic].en for v in page.links)
    with pytest.raises(ValidationError):
        page.entries[0].statement = "invented"
    loaded = Page.model_validate_json(page.model_dump_json(), strict=True)
    assert loaded == page
    validate_page(pack, loaded)
    call = reply({"entries": [FIRST, SECOND, THIRD], "question": QUESTION})
    assert compile_page(pack, call, [], TITLE, keys) == page


@pytest.mark.parametrize(
    "bad",
    [
        {"entries": [FIRST]},
        {"entries": [FIRST, FIRST, SECOND]},
        {"entries": [FIRST, SECOND, {**THIRD, "id": 3}]},
        {"entries": [FIRST, {**SECOND, "outcome": FIRST["outcome"]}]},
        {"entries": [{**FIRST, "cue": "Checking the lantern preview"}, SECOND]},
        {"entries": [{**FIRST, "cue": "lanter"}, SECOND]},
        {"entries": [{**FIRST, "outcome": "the lantern preview"}, SECOND]},
        {"entries": [FIRST, SECOND], "links": [{"topic": "invented"}]},
        {"entries": [FIRST, SECOND], "question": "The players preferred this."},
        {"entries": [FIRST, SECOND], "question": "What about https://example.com?"},
        {"entries": []},
    ],
)
def test_rejects_unbound_drafts(accounts: tuple[Pack, list[str]], bad: dict[str, Any]) -> None:
    pack, keys = accounts
    receipts: list[Receipt] = []
    with pytest.raises(RuntimeError, match="invalid answer"):
        compile_page(pack, reply({"question": QUESTION, **bad}), receipts, TITLE, keys)
    assert len(receipts) == 2


def test_keep_both_sides_with_disjoint_wording(accounts: tuple[Pack, list[str]]) -> None:
    pack, keys = accounts
    a, b, _ = keys
    note = pack.notes[b].model_copy(
        update={"experience": None, "statement": "A traveler checked the torch and missed a turn."}
    )
    pack = replace(pack, notes={**pack.notes, b: note})
    call = reply({"entries": [FIRST, {**SECOND, "cue": "checked the torch"}], "question": QUESTION})
    assert compile_page(pack, call, [], TITLE, [a, b]).contrasts == pack.views
    # The hidden account may neither widen the search nor enter the model's input.
    assert not compile_page(
        pack, never, [], TITLE, [a, b], reviews=ReviewState(excluded=[a])
    ).offered


def test_empty_and_ineligible_windows(accounts: tuple[Pack, list[str]]) -> None:
    pack, keys = accounts
    for bad in [
        ["unavailable"],
        [next(iter(pack.changes))],
        [next(iter(pack.proposals))],
        keys * 2,
        list(pack.notes)[:25],
    ]:
        with pytest.raises(ValueError):
            compile_page(pack, never, [], TITLE, bad)
    for title, offered in [(TITLE, []), ("Hatching eggs", keys)]:
        page = compile_page(pack, never, [], title, offered)
        assert not page.entries and not page.question and not page.links
        validate_page(pack, page)
    call = reply({"entries": [], "question": None})
    empty = compile_page(pack, call, [], TITLE, keys)
    assert not expand(pack, [empty], SCOPE, ReviewState(), TITLE)
    assert not compile_page(
        pack, never, [], TITLE, keys, reviews=ReviewState(excluded=keys)
    ).entries


def test_project_filter_before_prompt_and_ranking(
    accounts: tuple[Pack, list[str]], page: Page
) -> None:
    pack, keys = accounts
    a, b, c = keys
    project = ReviewState(
        excluded=[b, c], notes={a: [ReviewNote(id="private", text="unpublished")]}
    )
    sent: list[dict[str, Any]] = []
    call = reply({"entries": [FIRST], "question": QUESTION}, sent)
    filtered = compile_page(pack, call, [], TITLE, keys, reviews=project)
    assert sent == [
        {"title": TITLE, "accounts": [{"id": 0, "statement": pack.notes[a].statement}], "pairs": []}
    ]
    assert filtered.offered == (a,) and not filtered.contrasts
    assert expand(pack, [page], SCOPE, project, TITLE) == [a]
    assert expand(pack, [page], SCOPE, ReviewState(excluded=[a]), "checking") == []


def test_aliases_obey_scope_and_never_search_question(
    accounts: tuple[Pack, list[str]], page: Page
) -> None:
    pack, keys = accounts
    a, b, c = keys

    def search(query: str = TITLE, **scope: Any) -> list[str]:
        return expand(pack, [page, page], SCOPE.model_copy(update=scope), ReviewState(), query)

    assert sorted(search()) == sorted(keys)
    assert search("checking") == [a]
    assert search("confidence") == []
    assert search(channels=["discussion"]) == [c]
    assert search(apps=[pack.apps[c]]) == [c]
    assert sorted(search(genres=["puzzle"])) == sorted([a, b])
    assert search(excluded_pins=[b, a]) == [c]
    assert search(channels=["wiki"]) == []
    assert search(conflict="Other genre") == []
    assert search(unresolved=["Unknown"]) == []
    assert search(catalog_only=["Only a listing"]) == []
    assert c in expand(
        pack, [page], SCOPE.model_copy(update={"balanced": True}), ReviewState(), TITLE, limit=2
    )


def test_rebind_before_lookup(accounts: tuple[Pack, list[str]], page: Page) -> None:
    pack, keys = accounts
    changed = pack.notes[keys[0]].model_copy(update={"limit": "Another limitation."})
    for stale in [
        replace(pack, revision="f" * 64),
        replace(pack, notes={**pack.notes, changed.key: changed}),
        replace(pack, views=()),
    ]:
        with pytest.raises(ValueError, match="Stale"):
            expand(stale, [page], SCOPE, ReviewState(), TITLE)
    edits: list[dict[str, Any]] = [
        {"revision": "0" * 64},
        {"question": "What would you measure?"},
        {
            "entries": (
                page.entries[0].model_copy(update={"statement": "Invented."}),
                *page.entries[1:],
            )
        },
        {"links": (page.links[0].model_copy(update={"title": "Invented"}),)},
    ]
    for update in edits:
        with pytest.raises(ValueError, match="invalid"):
            validate_page(pack, page.model_copy(update=update))


def test_shelf_requires_nonempty_validated_distinct_titles(accounts, page):
    pack, keys = accounts
    empty = compile_page(pack, reply(dict(entries=[], question=None)), [], TITLE, keys)
    for selection in ([], [page, page], [empty], [page.model_copy(update={"revision": "b" * 64})]):
        with pytest.raises(ValueError):
            library.bind(pack, selection)
    owned = library.bind(pack, [page])
    assert owned.dataset == pack.revision and owned.pages == (page,)
    assert library.bind(pack, list(owned.pages)) == owned


def test_reject_wrong_digest_duplicate_key_truncated_and_oversized_files(
    accounts, page, tmp_path, monkeypatch
):
    pack, _ = accounts
    shelf = library.bind(pack, [page])
    path = tmp_path / "pages.json"
    with pytest.raises(ValueError, match="local file"):
        library.load(pack, path)
    good = shelf.model_dump_json()
    for bad in (
        good[:10],
        good.replace(page.revision, "1" * 64),
        good.replace(shelf.revision, "1" * 64),
        good.replace(pack.revision, "0" * 64),
        '{"format":"shadow",' + good[1:],
    ):
        path.write_text(bad)
        with pytest.raises(ValueError):
            library.load(pack, path)
    path.write_text(good)
    assert library.load(pack, path) == shelf
    monkeypatch.setattr(library, "MAX_BYTES", 8)
    with pytest.raises(ValueError, match="Oversized"):
        library.load(pack, path)


def test_omit_entire_restricted_window_even_if_excluded_record_unselected(accounts):
    pack, keys = accounts
    selected = compile_page(
        pack, reply(dict(entries=[FIRST, SECOND], question=QUESTION)), [], TITLE, keys
    )
    assert keys[-1] in selected.offered and keys[-1] not in [e.key for e in selected.entries]
    shelf = library.bind(pack, [selected])
    for key in keys:
        hidden = library.browse(
            shelf, pack.revision, ReviewState(excluded=[key]), "", selected.revision
        )
        assert hidden.page is None and not hidden.inspect_evidence and not hidden.topics
        assert not any(k in hidden.model_dump_json() for k in keys)


def test_unmounted_by_default_and_mcp_reads_each_project_revision(accounts, page, tmp_path):
    pack, keys = accounts
    state = ReviewState(notes={keys[0]: [ReviewNote(id="local", text="SECRET-OPERATOR-ONLY")]})
    lib = SnapshotLibrary(pack, "5" * 64, None, None, reviews=lambda: state, grades={})
    path = tmp_path / "shelf.json"
    path.write_text(library.bind(pack, [page]).model_dump_json())
    with pytest.raises(ValueError, match="regular"):
        gateway.server(replace(lib, evidence_preview=True), None, pages=path)

    async def run():
        nonlocal state
        async with Client(gateway.server(lib, None)) as client:
            assert "browse_mechanisms" not in {t.name for t in (await client.list_tools()).tools}
            assert not (await client.call_tool("dataset_status", {})).structured_content[
                "mechanism_pages"
            ]
        async with Client(gateway.server(lib, None, pages=path)) as client:
            tools = {t.name: t for t in (await client.list_tools()).tools}
            tool = tools["browse_mechanisms"]
            assert tool.annotations.read_only_hint and not tool.annotations.open_world_hint
            assert set(tool.input_schema["properties"]) == {"query", "revision"}
            assert (await client.call_tool("browse_mechanisms", {"revision": "../.."})).is_error

            async def get(**kwargs):
                result = await client.call_tool("browse_mechanisms", kwargs)
                assert not result.is_error and "SECRET" not in json.dumps(result.structured_content)
                return result.structured_content

            listing = await get(query="lantern")
            assert listing["topics"][0]["paired_views"] == 1 and listing["topics"][0]["games"] == 2
            assert not (await get(query="zzxxxzzz"))["topics"]
            opened = await get(revision=listing["topics"][0]["revision"])
            assert opened["inspect_evidence"] == dict(edition=lib.edition, keys=keys)
            assert opened["page"]["contrasts"] and opened["page"]["entries"][0]["limit"]
            assert not (
                await client.call_tool("inspect_evidence", opened["inspect_evidence"])
            ).is_error
            state = ReviewState(revision="rev2", excluded=[keys[1]])
            assert (await get(revision=page.revision))["matching"] == 0
            assert not (await get(query="lantern"))["topics"]
            state = ReviewState()
            assert (await get(revision=page.revision)) == opened

    asyncio.run(run())
