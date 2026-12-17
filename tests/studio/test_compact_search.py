"""Stable top-k, tied metadata, project exclusions and a final database order check."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace

import numpy as np
import pytest

from funatlas.studio import compact_search as search
from funatlas.studio.evidence_search import Question, constraints
from funatlas.studio.release import SnapshotLibrary
from funatlas.studio.revision_types import ReviewState
from tests.studio import test_evidence_brief as fixture

dataset = fixture.dataset
setup = fixture.setup


def test_tied_partition_matches_stable_full_sort():
    rng = np.random.default_rng(2410)
    for length in (0, 1, 2, 8, 40, 41, 192, 5000):
        scores = rng.integers(-5, 6, size=length).astype("f4")
        for limit in (0, 1, 5, 40, 192, 10000):
            expected = np.argsort(-scores, kind="stable")[:limit]
            assert np.array_equal(search.top(scores, limit), expected)


def test_numeric_guard_keeps_all_contenders():
    rows = np.zeros((50, 384), dtype="f4")
    rows[:, 0] = [0.8] * 40 + [0.7996] * 4 + [0.7] * 6
    rows[:, 1] = np.sqrt(1 - rows[:, 0] ** 2)
    query = np.eye(1, 384, dtype="f4")[0]
    assert search.shortlist(rows, query).tolist() == list(range(44))
    assert search.shortlist(rows[:13], query).tolist() == list(range(13))
    for invalid in (query[:-1], query * 0, query * np.nan):
        with pytest.raises(ValueError):
            search.shortlist(rows, invalid)


def test_shared_matrices_keep_eligibility_order(setup):
    base, _ = setup
    fast = search.CompactFinder(base.lib, base.matrix)
    ids = list(range(len(base.keys)))
    windows = [ids, ids[::-1], ids[::2], ids[1::2], [], ids[:10]]
    texts = ["action", "limit"]
    expected = [base.nearest(w, texts) for w in windows]
    with ThreadPoolExecutor(max_workers=4) as executor:
        calls = list(executor.map(lambda w: fast.nearest(w, texts), windows * 20))
    assert calls == expected * 20
    assert not fast.nearest(ids, [])
    assert not fast.statements.rows(tuple(ids[:3])).flags.writeable


def test_context_rechecks_current_exclusions_and_rescores_in_database(setup, monkeypatch):
    base, _ = setup
    proofs = []
    rows = [dict(key=k, vec=base.matrix[i].tolist()) for i, k in enumerate(base.keys)]

    class Db:
        def execute(self, text, params, **other):
            if other.get("binary"):
                return iter(rows)
            assert "ORDER BY s DESC,key" in text and params[1] == base.lib.edition
            proofs.append(params[2])
            return self

        def fetchall(self):
            return [dict(key=k) for k in proofs[-1][:40][::-1]]

    @contextmanager
    def db(_):
        yield Db()

    monkeypatch.setattr(SnapshotLibrary, "read", db)
    quick = search.ScopedFinder(base.lib, base.matrix)
    scope = constraints(base.lib.pack, Question(query=fixture.TEXT, genre="idle"))
    state = ReviewState()
    before = quick.passage(scope, state, "first")
    assert len(before) > 1 and before == proofs[-1][:40][::-1]
    state = ReviewState(excluded=before[:2])
    after = quick.passage(scope, state, "second")
    assert not set(proofs[-1]).intersection(before[:2]) and after == proofs[-1][:40][::-1]
    assert not quick.passage(scope.model_copy(update={"conflict": "conflict"}), state, "unsafe")
    assert not quick.passage(scope, ReviewState(excluded=base.keys), "none")
    assert len(proofs) == 2
    rows.pop()
    with pytest.raises(ValueError, match="incomplete"):
        search.ScopedFinder(base.lib, base.matrix)
    with pytest.raises(ValueError):
        search.CompactFinder(replace(base.lib, encoder=None), base.matrix)
