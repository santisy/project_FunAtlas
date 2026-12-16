"""Exercise the real CPU encoder, pgvector and frozen experiment without inference calls."""

import json

import pytest

from funatlas.studio.examples import Filter, find
from funatlas.studio.indexing import publish
from funatlas.studio.service import open_library
from scripts.studio.benchmark import benchmark
from scripts.studio.evidence_eval import measure
from scripts.studio.release import RESULTS

pytestmark = [pytest.mark.model, pytest.mark.db]


def test_full_corpus_vector_index_and_repeat_build(fresh_index):
    store, library, encoded = fresh_index
    lib, report = encoded
    assert report["new_vectors"] == report["units"] == len(lib.pack.apps) + len(lib.pack.studies)
    assert library.edition != lib.edition
    with library.pool.connection() as conn:
        repeated = publish(conn, lib.pack, lib.encoder)
        assert (
            repeated["edition"] == lib.edition
            and repeated["existing"]
            and not repeated["new_vectors"]
        )
    with open_library(store) as active:
        assert active.edition == lib.edition
        matches = find(
            active,
            Filter(
                query="a player dislikes linear upgrades",
                match="semantic",
                kind="reaction",
                app=2379780,
            ),
        )
        assert matches.results and all(
            c.app == 2379780 and c.kind == "reaction" for c in matches.results
        )
    with pytest.raises(ValueError):
        find(library, Filter(query="preview", match="semantic"))


def test_offline_routing_experiment(encoded):
    lib, _ = encoded
    result = benchmark(lib)
    assert result == json.loads((RESULTS / "routing.json").read_bytes())
    assert result["summary"]["outside"]["serving_after_development"]["wrong_plan"] == 0


def test_offline_evidence_search(encoded):
    lib, _ = encoded
    assert measure(lib) == json.loads((RESULTS / "evidence.json").read_bytes())
