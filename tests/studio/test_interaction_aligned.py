"""Preserve the pairing of each copied clause with its corresponding search words."""

import numpy as np
import pytest

from funatlas.studio import token_search as search
from funatlas.studio import token_vectors as vectors
from funatlas.studio.reading_list import Browse, Collection
from tests.studio import test_interaction_tools as support

dataset = support.dataset
setup = support.setup
tokens = support.tokens


@pytest.mark.parametrize("same_clause", [True, False])
@pytest.mark.parametrize("same_search", [True, False])
def test_paired_needs(setup, tokens, monkeypatch, same_clause, same_search):
    finder, _ = setup
    rank = search.TokenSearch(finder, vectors.load(tokens, finder.lib.pack, 256))
    api = Collection(finder, rank)
    query = "After the wait, do players upgrade, or save for later?"
    a, b = "the wait", "save for later"
    c, d = "I spent my coins", "I waited to buy"
    pairs = [(a, c), (a if same_clause else b, c if same_search else d)]
    request = Browse(
        query=query,
        titles="genre_only",
        genre="idle",
        method="token",
        focus=dict(
            mode="contrast",
            needs=[dict(clause=u, alternate=v) for u, v in pairs],
        ),
    )
    seen = []
    columns = []
    evaluate_assignments = search.assign
    values = {query: 0, a: 1, b: 2, c: 3, d: 4}

    def evaluate(group, text, encoded):
        seen.append(text)
        return np.eye(len(group.keys), dtype="d")[values[text]]

    def record(needs, limit):
        columns.extend(needs)
        return evaluate_assignments(needs, limit)

    monkeypatch.setattr(search._Corpus, "evaluate", evaluate)
    monkeypatch.setattr(search, "assign", record)
    panel = api.browse(request)
    assert len(panel.reports) >= 8
    assert sorted(seen) == sorted({query, *pairs[0], *pairs[1]})
    expected = list(dict.fromkeys(pairs))
    assert len(columns) == len(expected)
    for scores, (u, v) in zip(columns, expected, strict=True):
        target = np.zeros_like(scores)
        target[0] = 1
        target[values[u]] = target[values[v]] = 0.5
        np.testing.assert_array_equal(scores, target)
