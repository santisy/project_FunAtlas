"""Direct checks against tiny exhaustive oracles, without the player corpus or hidden requests."""

from itertools import permutations

import numpy as np
import pytest

from research.maker_workflows.interaction import evaluate, projection, slates
from research.maker_workflows.interaction.token_index import Passage


def test_late_aggregation_preserves_document_boundary_and_terms():
    q = np.asarray([[1, 0], [0, 1]])
    tokens = np.asarray([[1, 0], [0, 1], [1, 0], [1, 0], [0, 1]])
    start = np.asarray([0, 2, 4])
    actual = projection.maxsim(tokens, start, q)
    np.testing.assert_array_equal(actual, [[1, 1], [1, 0], [0, 1]])
    p = Passage(np.asarray([1, 3]), q, np.asarray([1, 0]))
    corpus = np.asarray([[0.5, 0.5], [1, 0], [0, 1]])
    scores = projection.vector_scores(tokens, start, corpus, np.asarray([1, 3, 1, 1]), p)
    np.testing.assert_array_equal(scores["pooled"], [0.5, 1, 0])
    np.testing.assert_array_equal(scores["maxsim"], [1, 0.5, 0.5])
    np.testing.assert_array_equal(scores["weighted"], [1, 0.75, 0.25])
    for bad in ([], [0, 0], [1, 4], [0, 2, 1], [0, 2, 5]):
        with pytest.raises(ValueError, match="alignment"):
            projection.maxsim(tokens, np.asarray(bad), q)


def test_zero_score_and_scale_invariance():
    np.testing.assert_array_equal(projection.scale([7, 7, 7]), np.zeros(3))
    x = np.asarray([[3, 0], [2, 5], [4, 9], [0, 0]])
    np.testing.assert_allclose(projection.scale(x), projection.scale(x * 3 + 8))
    with pytest.raises(ValueError, match="Nonfinite"):
        projection.scale([1.0, np.nan])


def test_group_preserves_scope_statistics_and_rare_word_weight():
    documents = {"a": "throw dice", "b": "secret dice", "c": "throw cards"}
    tokens = np.eye(6, dtype=np.float32)
    pieces = np.asarray([1, 2, 4, 2, 1, 3])
    starts = np.asarray([0, 2, 4, 6])
    vectors = np.asarray([[1, 0], [0, 1], [1, 1]], dtype=np.float32)
    scope = projection.group([2, 0], vectors, documents, tokens, pieces, starts, 5)
    try:
        assert scope.keys == ["c", "a"]
        assert list(scope.lexical("secret")) == [0, 0]
        assert scope.lexical("cards")[0] > 0 and scope.lexical("cards")[1] == 0
        assert scope.idf[3] > scope.idf[1]
        assert scope.idf[2] == scope.idf[3]
        assert scope.tokens.tolist() == tokens[[4, 5, 0, 1]].tolist()
    finally:
        scope.close()
    with pytest.raises(ValueError, match="scope"):
        projection.group([2, 2], vectors, documents, tokens, pieces, starts, 5)


def test_exact_distinct_pairs_against_exhaustion():
    rng = np.random.default_rng(789362)
    comparisons = 0
    for n in range(1, 19):
        for _ in range(50):
            a, b = rng.integers(0, 6, (2, n))
            order = slates.sets([a, b])
            assert len(set(order)) == len(order) == n
            remaining = set(order)
            for i in range(0, n - 1, 2):
                r, s = order[i : i + 2]
                assert a[r] + b[s] == max(a[u] + b[v] for u, v in permutations(remaining, 2))
                remaining -= {r, s}
                comparisons += 1
    assert comparisons == 4050


def test_legacy_copy_is_not_another_witness():
    notes = {
        "a": dict(statement="One player.", document="one", span="a"),
        "b": dict(statement="Another player", document="one", span="b"),
        "c": dict(statement="ONE PLAYER", document="two", span="c"),
        "d": dict(statement="New claim", document="three", span="a"),
        "e": dict(statement="One more", document="four", span="e"),
    }
    assert slates.independent(list(notes), notes) == ["a", "e"]


def test_positive_and_missing_controls_kept_distinct():
    cases = {str(i): {"author": f"a{i % 6}", "genre": str(i % 6)} for i in range(144)}
    hidden = {k: ["0", "8"] for k in cases if k != "0"}
    pool = list(map(str, range(24)))
    candidates = {f"m{x}": pool for x in range(34)}
    candidates["whole_plus.combined"] = pool
    candidates["rerank.combined"] = sorted(pool, key=lambda t: t != "8")
    original = {
        k: {
            "first": pool[:12],
            "arms": {"A": {"keys": pool[:8], "additional": {"keys": pool[12:]}}},
        }
        for k in hidden
    }
    rows = evaluate.order_results(cases, hidden, original, {k: candidates for k in hidden})
    assert not any(rows["0"]["whole_plus.combined"].values())
    report = evaluate.compare(cases, rows)
    assert report["tests"]["display"]["wins"] == 143
    assert report["tests"]["display"]["n"] == 144
    assert report["tests"]["display"]["pass"]
    assert not report["tests"]["candidates"]["pass"]
    assert report["tests"]["candidates"]["unresolved"] == 144
    assert report["totals"]["initial"][8] == 0
    assert report["totals"]["static"][24] == 143
