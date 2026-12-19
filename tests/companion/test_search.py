"""Use known development examples. The sealed design prompts are never test fixtures."""

from contextlib import closing

import numpy as np
import pytest

from scripts.companion.search import Query, Scope, Search
from scripts.companion.semantic import Semantic, build

RUSTY = 2666510
DICE = 2693930
SOW = Query(text="What do players think about automatic sowing in Rusty's Retirement?")
ROLL = Query(text="Does rolling dice mean adapting your strategy?", scope=Scope(app=DICE))


def test_natural_scope_and_distinct_roles(search):
    hits = search.run(SOW)
    assert hits.scope.app == RUSTY
    assert hits.keys[0] == search.run(SOW, plain=True).keys[0]
    rows = search.render(hits)["references"]
    assert {r["app"] for r in rows} == {RUSTY}
    assert {r["role"] for r in rows} == {"player", "rule"}
    assert any("macro planning" in r["statement"] for r in rows)
    assert any("leaving the game running" in r["statement"] for r in rows)
    assert len({search.k.pack.notes[k].digest for k in hits.keys}) == len(hits.keys)
    assert all({e.first, e.second} <= set(hits.keys) for e in hits.links)
    assert search.titles("Rusty's Retirement")[0]["app"] == RUSTY
    assert search.titles(str(DICE))[0]["app"] == DICE


def test_differing_reactions_and_order_of_exclusions(search):
    r = search.run(ROLL)
    pair = next(e for e in r.links if e.kind == "different_reactions")
    assert r.via[pair.second] == "checked link"
    for key in [pair.first, pair.second]:
        hit = search.run(ROLL, blocked={key})
        assert key not in hit.keys and key not in hit.matched and pair not in hit.links
        assert hit.eligible == r.eligible - 1
    assert len(search.run(ROLL.model_copy(update={"limit": 1})).keys) == 1
    assert not search.run(ROLL.model_copy(update={"limit": 1})).links


def test_hard_filters_apply_to_links_and_cannot_expand_scope(search):
    for s in [
        Scope(app=RUSTY, genre="idle", role="rule"),
        Scope(app=RUSTY, role="player"),
        Scope(genre="idle", topic="automation"),
        Scope(tradeoff="automation"),
        Scope(detail="condition_and_response"),
    ]:
        r = search.run(Query(text="automatic sowing and farm management", scope=s))
        for k in r.keys:
            assert not s.app or search.k.pack.apps[k] == s.app
            assert not s.genre or search.k.pack.genres[search.k.pack.apps[k]] == s.genre
            assert not s.role or search.k.index[k].role == s.role
            assert not s.topic or s.topic in search.k.pack.notes[k].topics
            assert not s.tradeoff or s.tradeoff in search.k.index[k].tradeoffs
            assert not s.detail or k in search.k.pack.player_details[s.detail]
    for q in (
        Query(text="Compare app id 1 and app id 2"),
        Query(text="app id 9999999999 dice"),
        Query(text="unmatchedxyz"),
        Query(text="dice", scope=Scope(app=RUSTY, genre="arcade")),
        Query(text='* " OR ( ! ^ ; -- %'),
    ):
        r = search.run(q)
        assert not r.keys and r.issue
        assert not search.render(r)["editorial_questions"]
    with pytest.raises(ValueError, match="tradeoff"):
        search.run(Query(text="something", scope=Scope(tradeoff="fake")))


def test_hosted_subset_never_sends_restored_text(search):
    assert len(search.public) == 18422
    restored = {k for k, v in search.k.index.items() if v.admission == "local_review"}
    assert not restored.intersection(search.public)
    with pytest.raises(ValueError):
        search.model_rows((next(iter(restored)),))
    r = search.run(SOW, public=True)
    assert r.keys and set(r.keys) <= search.public
    assert all(
        set(row) == {"game", "role", "date", "text", "id"} for row in search.model_rows(r.keys)
    )


def test_vectors_cannot_resurrect_a_hidden_source(search):
    class Stale:
        def rank(self, text, eligible):
            return [*search.run(ROLL).keys, *search.run(SOW).keys]

    with closing(Search(search.k, Stale())) as hybrid:
        blocked = set(search.run(SOW).keys)
        hits = hybrid.run(SOW, blocked=blocked)
        assert all(search.k.pack.apps[k] == RUSTY and k not in blocked for k in hits.keys)
        assert hybrid.run(ROLL, plain=True) == search.run(ROLL, plain=True)


def test_signed_vector_format_detects_damage(tmp_path, knowledge):
    from dataclasses import replace

    from funatlas.studio.statement_index import WIDTH

    subset = replace(
        knowledge, index={k: knowledge.index[k] for k in sorted(knowledge.by_app[DICE])[:5]}
    )

    class Constant:
        def query(self, text):
            return np.eye(1, WIDTH)[0]

        def passages(self, texts):
            return [self.query(t) for t in texts]

    path = tmp_path / "index"
    with pytest.raises(ValueError):
        Semantic(subset, Constant(), path)
    assert build(subset, Constant(), path) == 5
    assert Semantic(subset, Constant(), path).rank("text", set(subset.index)) == sorted(
        subset.index
    )
    with pytest.raises(FileExistsError):
        build(subset, Constant(), path)
    path.write_bytes(path.read_bytes()[:-20])
    with pytest.raises((AssertionError, ValueError, RuntimeError)):
        Semantic(subset, Constant(), path)
