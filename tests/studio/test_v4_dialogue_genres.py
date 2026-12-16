"""The labels here are synthetic partitions of archived fixtures, never a title taxonomy."""

import asyncio
from dataclasses import replace
from hashlib import sha256

import pytest
from mcp import Client

from funatlas.encoder_assets import MODEL_REV
from funatlas.studio.design_dialogue import offer
from funatlas.studio.design_evidence import GENRES, Coverage, provenance, scope_for
from funatlas.studio.design_mcp import server
from funatlas.studio.design_search import Search, sources
from funatlas.studio.discovery import describe
from funatlas.studio.engine import Prior, Request, advise
from funatlas.studio.fieldwork import EXPANDED
from funatlas.studio.indexing import edition_id
from funatlas.studio.lookup import Lookup, lookup
from funatlas.studio.records import Experience
from funatlas.studio.retrieval import evidence_apps, rank
from funatlas.studio.revision_types import ReviewNote, ReviewState
from funatlas.studio.revisions import Project
from funatlas.studio.sources import Source
from funatlas.studio.wiki import (
    CHANGES,
    CUTOFF,
    LICENSE_URL,
    WikiIdentity,
    WikiReference,
    attribution,
    history_url,
    identity_url,
    revision_url,
)
from scripts.studio.v4_dialogue_live import run_case
from scripts.studio.v4_dialogue_retrieval import BROAD, boundaries, measure, summarize
from tests.studio.test_v4_dialogue import BASE, PATCH, PLAN, PLAYER, TITLE, Script

SAMPLE = "reward card choices"
OTHER = 1811990
MISSING = 432380
CITED = {**BASE, "references": [{"key": PLAYER, "connection": "How could this apply?"}]}
REPLY = {**BASE, "revision": "I am changing the reference group."}
GAP = {"status": "insufficient", "answer": "The designated source is missing."}


def partition(pack):
    observed = sorted(pack.anchors.keys() | pack.candidates.keys())
    groups = dict.fromkeys(pack.catalog, "puzzle")
    groups.update({app: GENRES[i % len(GENRES)] for i, app in enumerate(observed)})
    groups.update({TITLE: "deckbuilder", OTHER: "puzzle"})
    return replace(pack, genres=groups, plan=pack.plan.model_copy(update={"pack": EXPANDED}))


@pytest.fixture
def grouped(library):
    return replace(library, pack=partition(library.pack))


def test_scope_uses_new_reference_title_and_ignores_stale_titles(pack):
    pack = partition(pack)
    prior = {
        "app": None,
        "channel": None,
        "roles": [],
        "titles": ["Slay the Spire", "Wildfrost"],
        "designer_text": "Slay the Spire. Now Wildfrost.",
        "previous_genres": ["deckbuilder"],
        "pins": [PLAYER],
        "revisit": [PATCH],
        "intent": "source",
    }
    new = scope_for(pack, **prior, question="Now Wildfrost.", coverage=Coverage(genres=["puzzle"]))
    assert new.apps == [OTHER] and new.genres == ["puzzle"]
    assert new.excluded_pins == [PLAYER] and not new.revisited
    compare = scope_for(
        pack,
        **prior,
        question="Compare with puzzle games.",
        coverage=Coverage(relation="compare", genres=["puzzle"]),
    )
    assert compare.balanced and compare.genres == ["deckbuilder", "puzzle"] and not compare.apps
    outside = scope_for(
        pack, **prior, question="Outside the original group.", coverage=Coverage(relation="outside")
    )
    assert set(outside.genres) == set(GENRES) - {"deckbuilder"}
    assert not outside.apps and not outside.revisited and outside.excluded_pins == [PLAYER]


def test_metadata_is_never_evidence_and_legacy_inputs_keep_their_encoding(pack):
    expanded = partition(pack)
    assert MISSING in expanded.catalog
    assert not evidence_apps(expanded, ["puzzle"], [MISSING])
    with pytest.raises(ValueError, match="expanded edition"):
        evidence_apps(pack, ["puzzle"])
    assert "genre" not in Request(question=SAMPLE).model_dump()
    assert "genre" not in Search(query=SAMPLE).model_dump()
    assert not {"genre", "across_genres"}.intersection(Lookup(query=SAMPLE).model_dump())
    assert set(Prior(question=SAMPLE, answer="", memory="").model_dump()) == {
        "question",
        "answer",
        "memory",
        "context",
        "cited",
    }


@pytest.mark.db
def test_explicit_incompatibility_fails_before_call_and_natural_title_does_not_widen(grouped):
    model = Script({**PLAN, "intent": "source", "titles": ["Slay the Spire"]}, BASE, GAP)
    for kwargs in ({"pins": [PLAYER]}, {"app": TITLE}):
        with pytest.raises(ValueError, match="genre"):
            advise(grouped, model, Request(question=SAMPLE, genre="arcade", **kwargs))
    assert not model.calls
    answer = advise(
        grouped, model, Request(question="What happened in Slay the Spire?", genre="arcade")
    )
    assert answer.grounding.scope.conflict and not answer.retrieved
    assert answer.status == "insufficient" and not answer.prior(SAMPLE).genres


@pytest.mark.db
def test_named_metadata_title_and_forced_filter_return_an_honest_gap(grouped):
    label = grouped.pack.catalog[MISSING].title
    model = Script({**PLAN, "intent": "source", "titles": [label]}, GAP)
    request = Request(question=f'What do players report in "{label}"?', genre="puzzle")
    answer = advise(grouped, model, request)
    assert answer.grounding.scope.apps == [MISSING]
    assert answer.grounding.scope.catalog_only == [label]
    assert answer.grounding.status == "no_candidates" and not answer.retrieved
    actual = lookup(grouped, Lookup(app=MISSING, genre="puzzle"))
    assert actual.status == "uncovered" and not actual.results
    assert actual.no_match == [MISSING]


@pytest.mark.db
@pytest.mark.parametrize("group", GENRES)
def test_filtered_examples_cover_term_search_filter_only_and_analogies(grouped, group):
    for args in (
        {},
        {"query": SAMPLE},
        {"query": "zzzzzzzz", "operator": "quantity", "phase": "reward"},
    ):
        result = lookup(grouped, Lookup(genre=group, **args))
        if "operator" not in args:
            assert result.results
        assert all(row.genre == group for row in result.results)
        assert all(row.citation.genre == group for row in result.related)
    assert {r.genre for r in sources(grouped, Search(query=SAMPLE, genre=group))} == {group}


@pytest.mark.db
def test_balancing_happens_before_sql_limit_even_for_small_groups(grouped):
    with grouped.read() as conn:
        initial = rank(conn, grouped, SAMPLE, study=False)
        assert len(initial.lexical) == 40
        outside = {
            app
            for app in grouped.pack.candidates
            if app not in {grouped.pack.apps[k] for k in initial.lexical}
        }
        sparse = rank(conn, grouped, SAMPLE, apps=sorted(outside), study=False)
        tail = sorted({grouped.pack.apps[k] for k in sparse.lexical})[:5]
        groups = dict.fromkeys(grouped.pack.catalog, "deckbuilder")
        groups.update(dict(zip(tail, GENRES[1:], strict=True)))
        lib = replace(grouped, pack=replace(grouped.pack, genres=groups))
        balanced = rank(conn, lib, SAMPLE, study=False, balanced=True)
    assert {groups[lib.pack.apps[k]] for k in initial.lexical} == {"deckbuilder"}
    assert {groups[lib.pack.apps[k]] for k in balanced.lexical[:6]} == set(GENRES)
    rows = lookup(lib, Lookup(query=SAMPLE, across_genres=True, limit=6)).results
    assert {r.genre for r in rows} == set(GENRES)
    with pytest.raises(ValueError, match="without a game"):
        lookup(lib, Lookup(query=SAMPLE, across_genres=True, genre="arcade"))


@pytest.mark.db
@pytest.mark.model
def test_vector_semantic_rerank_exclusions_and_genre_balance(encoded):
    source, _ = encoded
    lib = replace(source, pack=partition(source.pack))
    with lib.read() as conn:
        result = rank(conn, lib, SAMPLE, study=False, balanced=True)
        filtered = rank(conn, lib, SAMPLE, study=False, genres=["puzzle"], channels=["review"])
    assert {lib.pack.genres[lib.pack.apps[k]] for k in result.vector[:6]} == set(GENRES)
    assert filtered.vector
    filters = Lookup(query=SAMPLE, match="semantic", across_genres=True, limit=6)
    assert {r.genre for r in lookup(lib, filters).results} == set(GENRES)
    reviewed = replace(lib, reviews=lambda: ReviewState(revision="one", excluded=result.vector))
    with reviewed.read() as conn:
        again = rank(conn, reviewed, SAMPLE, study=False, balanced=True)
    assert again.vector and not set(result.vector).intersection(again.vector + again.lexical)


@pytest.mark.db
@pytest.mark.model
def test_independent_replay_cannot_see_answer_key(encoded, tmp_path):
    """Substitute the scoring key, keeping every planner input and retrieval arm unchanged."""
    source, _ = encoded
    lib = replace(source, pack=partition(source.pack))
    path, cache = tmp_path / "synthetic.tsv", tmp_path / "receipt.json"
    model = Script({**PLAN, "coverage": {"relation": "compare"}})

    def simulate(key, call):
        path.write_text(f"id\tkey\thistory\tquestion\none\t{key}\tA choice.\t{SAMPLE}\n")
        return measure(lib, holdout=path, cache=cache, model=call)

    first = simulate(PLAYER, model)
    assert PLAYER not in str(model.calls) and PLAYER not in cache.read_text()
    assert first == simulate(PLAYER, None)
    second = simulate(PATCH, None)
    assert first["rows"][0]["rankings"] == second["rows"][0]["rankings"]
    assert len(first["broad"]) == len(BROAD)
    assert all(len(row["balanced"]["groups10"]) == len(GENRES) for row in first["broad"])


@pytest.mark.db
def test_mcp_followup_keeps_scope_then_switches_with_no_stale_sources(grouped):
    model = Script(
        PLAN,
        CITED,
        {**PLAN, "coverage": {"relation": "continue"}},
        REPLY,
        {**PLAN, "coverage": {"relation": "outside"}},
        REPLY,
        {**PLAN, "coverage": {"relation": "compare"}},
        REPLY,
        {**PLAN, "coverage": {"relation": "continue", "genres": ["deckbuilder"]}},
        REPLY,
    )

    async def run():
        async with Client(server(grouped, model)) as client:
            result = await client.call_tool(
                "find_examples", {"filters": {"genre": "arcade", "query": SAMPLE}}
            )
            assert {r["genre"] for r in result.structured_content["results"]} == {"arcade"}
            for request, expected in [
                ({"question": SAMPLE, "genre": "deckbuilder", "pins": [PLAYER]}, {"deckbuilder"}),
                ({"question": "What if the cost is hidden?"}, {"deckbuilder"}),
                (
                    {"question": "Now compare against other genres.", "pins": [PLAYER]},
                    set(GENRES) - {"deckbuilder"},
                ),
                ({"question": "Compare across all genres."}, set(GENRES)),
                ({"question": "Switch the reference group.", "genre": "idle"}, {"idle"}),
            ]:
                result = await client.call_tool("consult_design", request)
                assert not result.is_error
                body = result.structured_content
                assert set(body["grounding"]["by_genre"]) == expected
                if len(expected) == 5:
                    assert body["grounding"]["scope"]["excluded_pins"] == [PLAYER]
                    assert PLAYER not in body["retrieved"]

    asyncio.run(run())


@pytest.mark.db
def test_project_attachment_and_withdrawal_across_real_mcp_clients(grouped, tmp_path):
    root = tmp_path / "private"
    project = Project(grouped, "demo", root)
    text = "Only the left button worked in the demo."
    model = Script(PLAN, CITED, PLAN, {**CITED, "answer": text}, PLAN, REPLY)
    arguments = {"question": SAMPLE, "pins": [PLAYER]}

    async def run():
        local = replace(grouped, reviews=project)
        async with Client(server(local, model)) as first:
            submitted = await first.call_tool(
                "submit_feedback",
                {
                    "category": "playtest",
                    "build": "demo-1",
                    "evidence": PLAYER,
                    "observation": text,
                },
            )
            receipt = submitted.structured_content
            assert receipt["status"] == "pending" and text not in str(receipt)
            pending = await first.call_tool("consult_design", arguments)
            assert not pending.is_error and text not in str(model.calls)
        approved = project.decide(receipt["id"], receipt["step"], "attach", share=True)
        reopened = replace(grouped, reviews=Project(grouped, "demo", root))
        async with Client(server(reopened, model)) as second:
            active = await second.call_tool("consult_design", arguments)
            assert not active.is_error and active.structured_content["turn"] == 1
            assert text in str(model.calls[-1]) and text not in str(model.calls[-2])
            assert text in str(active.structured_content["grounding"]["project"])
            project.decide(approved.id, approved.step, "withdraw")
            removed = await second.call_tool("consult_design", arguments)
            assert not removed.is_error and removed.structured_content["turn"] == 2
            assert text not in str(model.calls[-2:]) + str(removed.structured_content)
            assert not removed.structured_content["grounding"]["project"]["notes"]

    asyncio.run(run())


@pytest.mark.db
def test_project_uses_single_snapshot_and_shares_only_approved_observations(grouped):
    calls = []

    def latest():
        calls.append(True)
        return ReviewState(
            revision="v1",
            notes={
                PLAYER: [
                    ReviewNote(id="review-a", text="Review was private."),
                    ReviewNote(
                        id="review-b", text="Prototype has two buttons.", share_with_model=True
                    ),
                ]
            },
        )

    public = Request(question="What does this person report?", pins=[PLAYER])
    model = Script(PLAN, CITED)
    local = replace(grouped, reviews=latest)
    answer = advise(local, model, public)
    assert len(calls) == 1 and answer.prior(SAMPLE).review_revision == "v1"
    assert "Review was private." not in str(model.calls) + answer.model_dump_json()
    assert model.calls[-1][1]["evidence"][0]["project_notes"] == [
        {"id": "review-b", "text": "Prototype has two buttons."}
    ]
    assert list(answer.grounding.project.notes) == [PLAYER]
    assert answer.sources[0].statement == grouped.pack.notes[PLAYER].statement
    control = advise(grouped, Script(PLAN, CITED), public)
    assert control.retrieved == answer.retrieved and control.grounding.project is None


@pytest.mark.db
def test_reviewed_exclusion_removes_cached_suggestion_old_pin_and_analogy(grouped):
    history = [
        Prior(
            question=SAMPLE,
            answer="Retract that suggestion.",
            memory="Private prior.",
            cited=[PLAYER],
            review_revision="v1",
        )
    ]
    excluded = list(grouped.pack.anchors[TITLE])
    local = replace(grouped, reviews=lambda: ReviewState(revision="v2", excluded=excluded))
    model = Script(PLAN, REPLY)
    with pytest.raises(ValueError, match="excluded"):
        advise(local, model, Request(question=SAMPLE, pins=[PLAYER]), history)
    assert not model.calls
    answer = advise(local, model, Request(question=SAMPLE), history)
    assert not set(excluded).intersection(answer.retrieved)
    assert "Retract that suggestion." not in str(model.calls) and "Private prior." not in str(
        model.calls
    )
    assert "previous_sources" not in model.calls[0][1]
    assert history[0].answer and history[0].cited
    for kwargs in ({"kind": "change"}, {"phase": "start", "operator": "quantity"}):
        result = lookup(local, Lookup(app=TITLE, genre="deckbuilder", **kwargs))
        assert not result.results and not result.related
        assert result.project.excluded_count == len(excluded)


@pytest.fixture
def article(pack):
    pack = partition(pack)
    note = pack.notes[PLAYER]
    title = "Fixture (video game)"
    ref = WikiReference(
        app=TITLE,
        game=pack.catalog[TITLE].title,
        genre="deckbuilder",
        qid="Q987654321",
        pageid=991,
        title=title,
        revision=992,
        timestamp=CUTOFF,
        fetched=CUTOFF,
        url=revision_url(992),
        history=history_url(991),
        credit=attribution(title, 992),
        license="CC-BY-SA-4.0",
        license_url=LICENSE_URL,
        changes=CHANGES,
        identity=WikiIdentity(method="P1733", revision=993, url=identity_url(993)),
        section="Gameplay",
        sha256=sha256(b"fixture").hexdigest(),
        nbytes=7,
    )
    info = Source(
        key=note.source,
        game=pack.sources[note.source].game,
        channel="wiki",
        language="english",
        created=int(CUTOFF.timestamp()),
        fetched=CUTOFF,
        wiki=ref,
        sha256=ref.sha256,
        nbytes=ref.nbytes,
    )
    rule = note.model_copy(
        update={"kind": "rule", "digest": ref.sha256, "statement": "One card is drawn."}
    )
    return replace(
        pack, sources=pack.sources | {note.source: info}, notes=pack.notes | {PLAYER: rule}
    ), ref


def test_wikipedia_rules_retain_revision_without_counting_as_player_reports(article):
    pack, ref = article
    scope = scope_for(pack, designer_text="", titles=[], roles=["wiki"], channel=None, app=TITLE)
    row = describe(pack, "0" * 64, [PLAYER]).records[0]
    context = {"pins": [PLAYER], "prior": []}
    offer(pack, [row], context)
    assert context["evidence"][0]["wiki"] == {"title": ref.title, "revision": 992}
    origin = provenance(pack, scope, [row], [PLAYER], "source").origins[0]
    assert origin.wiki == ref and origin.platform == "wikipedia" and origin.url == ref.url
    assert not row.experience and not row.version and not row.relation
    case = {
        "track": "holdout",
        "target": PLAYER,
        "scope": scope.model_dump(),
        "rankings": {"legacy": [PLAYER], "scoped": [PLAYER]},
    }
    assert summarize(pack, [case])["all"]["scoped"]["with_player_account5"] == 0
    assert not boundaries(pack, [case])["violations"]
    case["rankings"]["scoped"] = [PATCH]
    assert boundaries(pack, [case])["violations"] == 1


@pytest.mark.db
def test_article_attribution_survives_mcp_serialization(article, library):
    pack, ref = article
    lib = replace(library, pack=pack, edition=edition_id(pack, MODEL_REV))
    question = {
        "question": "Which rule does this article describe?",
        "pins": [PLAYER],
        "channel": "wiki",
        "genre": "deckbuilder",
    }
    model = Script(
        {**PLAN, "intent": "source"}, {**CITED, "answer": "Wikipedia describes drawing one card."}
    )

    async def run():
        rows = []
        async with Client(server(lib, model)) as client:
            await run_case(
                client, model, pack, "article", [question], rows, False, source_policy=True
            )
        response = rows[0]["response"]
        assert rows[0]["inspection"]
        assert response["sources"][0]["wiki"] == ref.model_dump(mode="json")
        assert response["grounding"]["origins"][0]["wiki"] == response["sources"][0]["wiki"]

    asyncio.run(run())


def test_unassessed_experience_is_explicit(pack):
    note = pack.notes[PLAYER]
    value = Experience(stance="unassessed", mechanic="The reward choice.", review="model-checked")
    pack = replace(pack, notes=pack.notes | {PLAYER: note.model_copy(update={"experience": value})})
    row = describe(pack, "0" * 64, [PLAYER]).records[0]
    data = {"pins": [PLAYER], "prior": []}
    offer(pack, [row], data)
    item = data["evidence"][0]
    assert item["stance"] == "unassessed" and "response" not in item
