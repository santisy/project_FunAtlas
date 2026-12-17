"""Exact prefiltered and postfiltered selection on tied scores."""

import numpy as np
import pytest

from research.maker_workflows.scope_routing.arrays import Tables, select
from research.maker_workflows.scope_routing.compare import classify
from research.maker_workflows.vector_backends.bench import Inputs


def test_ties_and_scan():
    rng = np.random.default_rng(12)
    for n in (0, 1, 39, 40, 41, 249, 10000):
        ids = rng.permutation(n)
        for bound in (1, 3, 100):
            scores = rng.integers(-bound, bound, size=n)
            want = ids[np.lexsort((ids, -scores))][:40].tolist()
            assert select(scores, ids) == want
    with pytest.raises(ValueError):
        select(np.ones(2), np.ones(1))


def test_planes_preserve_exclusions():
    data = object.__new__(Inputs)
    rng = np.random.default_rng(161)
    data.docs = rng.integers(-2, 3, size=(420, 32)).astype(np.float32)
    data.vectors = rng.integers(-2, 3, size=(5, 32)).astype(np.float32)
    data.genre = rng.integers(0, 3, 420)
    data.game = rng.integers(0, 20, 420)
    data.live = rng.integers(0, 2, 420)
    planes = Tables(data)
    for label in ("global", "clause", "genre", "title", "masked"):
        for q in range(5):
            job = dict(label=label, q=q, genre=q % 3, game=q)
            assert planes.scoped(job) == data.scan(job) == planes.global_filter(job)


def test_planner_names():
    assert classify(["Index Scan", "cohort_3"]) == "genre_hnsw"
    assert classify(["records_game"]) == "scalar"
    assert classify(["corpus_hnsw"]) == "global_hnsw"
    assert classify(["Seq Scan"]) == "scan"
