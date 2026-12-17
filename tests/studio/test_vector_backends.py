"""Synthetic checks for scope, missing neighbors and workload accounting."""

import numpy as np
import pytest

from research.maker_workflows.vector_backends.bench import Inputs, condition, run
from research.maker_workflows.vector_backends.score import measure, reference, score


def toy():
    data = Inputs.__new__(Inputs)
    data.genre = np.array([0, 1, 0, 1])
    data.game = np.array([1, 2, 3, 2])
    data.live = np.array([0, 1, 1, 0])
    data.jobs = [
        dict(q=0, label=k, genre=0, game=2)
        for k in ("global", "genre", "title", "masked", "clause")
    ]
    data.docs = np.array([[1, 0], [0, 1], [-0.6, 0.8], [-1, 0]], dtype=np.float32)
    data.vectors = np.array([[1, 0]], dtype=np.float32)
    return data


def test_precise_and_sparse():
    data = toy()
    assert [data.scan(j) for j in data.jobs] == [[0, 1, 2, 3], [0, 2], [1, 3], [2], [0, 2]]
    expected = run(data, dict(scan=data.scan), 0)
    other = run(data, dict(scan=data.scan), 1)
    assert expected["ranks"] == other["ranks"]
    mat, gold = reference(data)
    checks = score(data, mat, gold, expected)["scan"]
    assert all(v["matched"] and v["exact"] and v["recall"] == 1 for v in checks.values())
    expected["ranks"]["scan"]["3"] = [0]
    with pytest.raises(ValueError, match="Out of scope"):
        score(data, mat, gold, expected)


def test_boundary_rounding_and_short_list():
    one = measure([1, 3], [1, 2], {1: 1, 2: 0.92, 3: 0.91999999})
    assert one["recall"] == 0.5 and not one["matched"] and not one["severe"]
    two = measure([1, 3], [1, 2], {1: 1, 2: 0.92, 3: 0.8})
    assert two["severe"] and not two["short"]
    missing = measure([], [1], {1: 0.2})
    assert missing["short"] and missing["empty"] and missing["severe"]
    with pytest.raises(ValueError):
        measure([1, 1], [1, 2], {1: 1, 2: 0})


def test_filter_representation():
    assert condition(dict(label="masked", genre=17)) == "genre = 17 AND allowed = 1"
    assert condition(dict(label="title", game=4)) == "game = 4"
    with pytest.raises(ValueError):
        condition(dict(label="unrecognized"))
    with pytest.raises(ValueError):
        condition(dict(label="clause", genre="other"))
    with pytest.raises(ValueError):
        run(toy(), {"bad": lambda j: [1, 1]}, 0)
