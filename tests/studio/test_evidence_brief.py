"""Release identity, valid passages, scope, model boundaries and MCP calls without a network."""

import asyncio
import json
from contextlib import nullcontext
from dataclasses import replace
from datetime import UTC, datetime

import numpy as np
import pytest
from mcp import Client
from pydantic import ValidationError

from funatlas.flash import MODEL, Completion, Usage, request_digest
from funatlas.studio import evidence_brief as brief
from funatlas.studio import evidence_roles as roles
from funatlas.studio import evidence_search as es
from funatlas.studio import research_answer as ra
from funatlas.studio import research_plan, window_selection
from funatlas.studio import statement_index as si
from funatlas.studio.billing import FINGERPRINT
from funatlas.studio.evidence_gateway import server
from funatlas.studio.release import SnapshotLibrary
from funatlas.studio.retrieval import Matches, Ranking
from funatlas.studio.revision_types import ReviewNote, ReviewState

TEXT = "How can returning players tell what they can buy after time offline?"
REQUEST = dict(query=TEXT, genre="idle")
PLAN = dict(
    focus=["clock"],
    pivot=["cap"],
    probes=["I returned to full storage", "I found no progress after a break"],
    need="Does the player state their reason?",
)
DRAFT = dict(
    cite=[1, 2],
    missing=None,
    hypothesis="Show affordable options on return.",
    test="Compare purchases before leaving.",
)


class TestEncoder:
    """Reproducible basis vectors for structural tests. No natural language judgments."""

    @staticmethod
    def query(_):
        return [1.0] + [0.0] * (si.WIDTH - 1)

    def passages(self, items):
        return [self.query(x) for x in items]


class Recorded:
    def __init__(self, edits=None):
        self.inputs = []
        self.edits = edits or {}

    def __call__(self, name, body):
        self.inputs.append((name, body))
        messages = {
            "brief-mode": {"propose": True, "compare": False},
            "brief-plan": PLAN,
            "brief-pick": dict(first=[1], second=[3], gap="cheap upgrade on return"),
            "brief-locate": dict(keep=[1, 3], gap=None),
            "brief-draft": DRAFT,
            "brief-correct": DRAFT,
            **self.edits,
        }
        return Completion(
            input_sha256=request_digest(body),
            requested_at=datetime.now(UTC),
            model=MODEL,
            fingerprint=FINGERPRINT,
            ms=7,
            finish="stop",
            usage=Usage(prompt_tokens=25, prompt_cache_hit_tokens=12, completion_tokens=10),
            content=json.dumps(messages[name]),
        )


@pytest.fixture(scope="module")
def dataset(pack):
    notes = pack.notes.copy()
    ids = [k for k, n in notes.items() if pack.sources[n.source].channel == "review"]
    app = pack.apps[ids[0]]
    genres = {game: ("puzzle" if game == app else "idle") for game in set(pack.apps.values())}
    for i, key in enumerate(ids):
        notes[key] = notes[key].model_copy(
            update={
                "statement": f"One player bought upgrade {i} with their offline savings after returning."
            }
        )
    return replace(pack, notes=notes, genres=genres)


@pytest.fixture()
def setup(dataset, monkeypatch, tmp_path):
    path = tmp_path / "matrix"
    encoder = TestEncoder()
    si.build(path, dataset, encoder)
    matrix = si.load(path, dataset)
    lib = SnapshotLibrary(dataset, "f" * 64, encoder, None, grades={})
    monkeypatch.setattr(SnapshotLibrary, "read", lambda self: nullcontext())

    def rank(conn, lib, q, *, apps, genres, channels, excluded, study, mode="hybrid"):
        assert not study
        keys = [
            k
            for k, _ in si.documents(lib.pack)
            if (not apps or lib.pack.apps[k] in apps)
            and (not genres or lib.pack.genres[lib.pack.apps[k]] in genres)
            and k not in excluded
            and lib.pack.sources[lib.pack.notes[k].source].channel in channels
        ]
        return Ranking(keys[:40], keys[::-1][:40], Matches({}, {}, False), {})

    monkeypatch.setattr(es, "rank", rank)
    monkeypatch.setattr(window_selection, "rank", rank)
    return es.Finder(lib, matrix), path


def test_checked_matrix_is_read_only_and_bound_to_order_and_text(setup):
    finder, path = setup
    assert not finder.matrix.flags.writeable
    assert np.allclose(np.linalg.norm(finder.matrix, axis=1), 1)
    with pytest.raises(FileExistsError):
        si.build(path, finder.lib.pack, TestEncoder())
    changed = replace(finder.lib.pack, revision="0" * 64)
    with pytest.raises(ValueError):
        si.load(path, changed)
    notes = finder.lib.pack.notes.copy()
    key = finder.keys[0]
    notes[key] = notes[key].model_copy(update={"statement": "A different account."})
    with pytest.raises(ValueError):
        si.load(path, replace(finder.lib.pack, notes=notes))
    raw = bytearray(path.read_bytes())
    raw[110] ^= 1
    path.write_bytes(raw)
    with pytest.raises(ValueError):
        si.load(path, finder.lib.pack)
    path.write_bytes(raw[:100])
    with pytest.raises(ValueError):
        si.load(path, finder.lib.pack)


def test_malformed_vectors_and_symlinks_fail_closed(dataset, tmp_path):
    class Broken(TestEncoder):
        @staticmethod
        def query(_):
            return [0] * 384

    path = tmp_path / "bad"
    with pytest.raises(ValueError):
        si.build(path, dataset, Broken())
    assert not path.exists()
    path.symlink_to(tmp_path / "unrelated")
    with pytest.raises(ValueError):
        si.load(path, dataset)
    with pytest.raises(FileExistsError):
        si.build(path, dataset, TestEncoder())


def test_local_gap_respects_scope_and_excludes_prior_sources(setup):
    finder, _ = setup
    page = brief.local(finder, brief.Local(**REQUEST))
    assert page == brief.local(finder, brief.Local(**REQUEST))
    assert len(page.observations) == 8 and not page.receipts and page.discussion is None
    assert all(
        r.genre == "idle" and r.channel in {"review", "discussion"} for r in page.observations
    )
    assert [r.key for r in page.observations] == page.inspect_evidence.keys
    request = brief.Local(
        **REQUEST, previous=page.inspect_evidence, gap="progress lost after reset"
    )
    added = brief.local(finder, request)
    assert added.supplement == added.inspect_evidence.keys
    assert {r.document for r in page.observations}.isdisjoint(
        r.document for r in added.observations
    )
    banned = page.observations[0].key
    new = es.Finder(
        replace(finder.lib, reviews=lambda: ReviewState(excluded=[banned], revision="1")),
        finder.matrix,
    )
    with pytest.raises(ValueError):
        brief.local(new, request)
    current = brief.local(new, brief.Local(**REQUEST))
    assert current.identity != page.identity and banned not in current.inspect_evidence.keys
    with pytest.raises(ValueError):
        brief.local(
            finder,
            request.model_copy(
                update={"previous": page.inspect_evidence.model_copy(update={"edition": "c" * 64})}
            ),
        )


def test_same_source_and_exact_copies_do_not_count_twice(setup):
    finder, _ = setup
    p = finder.lib.pack
    first, other, *_ = es.independent(p, finder.keys)
    assert es.independent(p, [first, other, first]) == [first, other]
    assert es.independent(p, [first, other, first], excluding=[first]) == [other]
    for k, v in [
        ("statement", p.notes[first].statement.upper()),
        ("span", p.notes[first].span),
        ("source", p.notes[first].source),
    ]:
        alias = p.notes[other].model_copy(update={k: v})
        changed = replace(p, notes={**p.notes, other: alias})
        assert es.independent(changed, [first, other]) == [first]
        with pytest.raises(ValueError):
            ra.read(changed, "design", [first, other], json.dumps(DRAFT))


@pytest.mark.parametrize("strategy", ["explore", "locate"])
def test_hosted_replay_resolves_exact_sources_and_preserves_the_question(setup, strategy):
    finder, _ = setup
    model = Recorded()
    req = brief.Hosted(**REQUEST, strategy=strategy)
    answer = brief.hosted(finder, req, model)
    assert len(answer.receipts) == 4 and len(answer.observations) == 8
    assert [r.key for r in answer.observations if r.selected] == answer.discussion.citations
    assert answer.discussion.test == DRAFT["test"]
    assert answer.discussion.hypothesis == DRAFT["hypothesis"]
    assert not answer.limitations
    assert all(TEXT in str(body) for _, body in model.inputs)
    writer = json.loads(model.inputs[-1][1]["messages"][1]["content"])
    assert [r[2] for r in writer["rows"]] == [r.statement for r in answer.observations]
    assert not any(probe in str(writer) for probe in PLAN["probes"])
    assert set(writer) == {"question", "genre", "rows"}
    short = brief.hosted(finder, req, Recorded(), synthesize=False)
    assert short.identity == answer.identity and short.discussion is None
    assert len(short.receipts) == 3 and not any(r.selected for r in short.observations)


def test_private_observations_are_excluded_from_provider_and_client(setup):
    finder, _ = setup
    p = finder.lib.pack
    selected = brief.local(finder, brief.Local(**REQUEST)).observations[0]
    hidden = ReviewNote(id="inside", text="PRIVATE OBSERVATION")
    state = ReviewState(revision="local", notes={selected.key: [hidden]})
    model = Recorded()
    result = brief.hosted(
        es.Finder(replace(finder.lib, reviews=lambda: state), finder.matrix),
        brief.Hosted(**REQUEST),
        model,
    )
    assert "PRIVATE OBSERVATION" not in str(model.inputs) + result.model_dump_json()
    assert result.project.revision == "local"
    assert p.notes[selected.key].statement in str(model.inputs)


def test_bad_scope_is_rejected_before_dispatch(setup):
    finder, _ = setup
    model = Recorded()
    app = next(a for a, v in finder.lib.pack.genres.items() if v == "puzzle")
    for n in (app, 2147483647):
        with pytest.raises(ValueError):
            brief.hosted(finder, brief.Hosted(**REQUEST, app=n), model)
    with pytest.raises(ValueError):
        brief.hosted(finder, brief.Hosted(query="!!"), model)
    assert not model.inputs


def test_known_malformed_reply_is_retried_once_and_never_becomes_evidence(setup):
    finder, _ = setup
    invalid = dict(**{**DRAFT, "cite": [23]})
    model = Recorded({"brief-draft": invalid, "brief-correct": invalid})
    response = brief.hosted(finder, brief.Hosted(**REQUEST), model)
    assert response.discussion is None and len(response.receipts) == 5
    assert len(response.limitations) == 2 and not any(r.selected for r in response.observations)
    assert DRAFT["hypothesis"] not in response.model_dump_json()
    with pytest.raises(RuntimeError):

        def uncertain(*args):
            raise RuntimeError("lost connection")

        brief.hosted(finder, brief.Hosted(**REQUEST), uncertain)


def test_strict_binding_and_controlled_normalization(setup):
    finder, _ = setup
    p = finder.lib.pack
    keys = es.independent(p, finder.keys)[:5]
    title = p.catalog[p.apps[keys[0]]].title

    def extract(first):
        return roles.parse(keys, json.dumps(dict(first=first, second=[], gap=None)), pack=p)

    assert extract([[1, title]])[0] == keys[:1]
    assert extract([[1, 2]])[0] == keys[:2]
    assert extract([[1, p.notes[keys[0]].statement]])[0] == keys[:1]
    for bad in ([[1, "forged"]], [False], ["1"], [6], [-1], [0], [1.0], [[[1]]]):
        with pytest.raises(ValueError):
            extract(bad)
    with pytest.raises(ValueError):
        roles.parse(keys, '{"first":[1],"first":[2],"second":[],"gap":null}')
    with pytest.raises(ValueError):
        roles.checked_draft(p, "design", keys, json.dumps({**DRAFT, "rogue": "unsupported"}))
    assert (
        roles.checked_draft(p, "design", keys, json.dumps({**DRAFT, "unused": None}))[1] == keys[:2]
    )
    for value in ([1, 2], [1, 1], [99]):
        with pytest.raises(ValueError):
            ra.read(p, "account", keys, json.dumps({**DRAFT, "cite": value}))


def test_no_citations_suppresses_suggestion_and_hides_discarded_fields(setup):
    finder, _ = setup
    reply = Recorded({"brief-draft": {**DRAFT, "cite": [], "missing": "Invented claim"}})
    result = brief.hosted(finder, brief.Hosted(**REQUEST), reply)
    assert not result.discussion.citations
    assert not result.discussion.hypothesis and not result.discussion.test
    assert "Invented" not in result.model_dump_json()


def test_research_plan_truncates_only_trailing_probes_before_search():
    text = json.dumps({**PLAN, "probes": [*PLAN["probes"], "spurious search"]})
    assert research_plan.parse(text).probes == PLAN["probes"]
    with pytest.raises(ValidationError):
        research_plan.parse(text, strict=True)
    with pytest.raises(ValidationError):
        brief.Local(**REQUEST, probes=["aa", "aa"])
    with pytest.raises(ValidationError):
        brief.Hosted(**REQUEST, system="claim success")


def test_no_paid_tools_by_default_and_unknown_argument_before_billing(setup):
    finder, path = setup

    async def run():
        async with Client(server(finder.lib, path)) as client:
            tools = {r.name: r.annotations for r in (await client.list_tools()).tools}
            assert tools["gather_player_evidence"].read_only_hint
            assert not set(tools) & {"consult_player_evidence", "prepare_player_brief"}
        model = Recorded()
        async with Client(server(finder.lib, path, model)) as client:
            for args in (
                dict(question=REQUEST, bypass=True),
                dict(question={**REQUEST, "extra": True}),
            ):
                response = await client.call_tool("consult_player_evidence", args)
                assert response.is_error
        assert model.inputs == []

    asyncio.run(run())
