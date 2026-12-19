"""The shorter startup path must reproduce the full release and keep live checks on outgoing text."""

from contextlib import closing
from dataclasses import replace

import pytest

from research.companion import hosted
from research.companion.meter import read
from scripts.companion import screen
from scripts.companion import search as finder


def test_pinned_allow_lists_equal_full_source_and_policy_replay(knowledge, search):
    from scripts.companion.knowledge import load
    from scripts.companion.search import Search

    assert screen.encode(knowledge, search.public) == screen.FILE.read_bytes()
    with closing(Search(load())) as live:
        assert live.public == search.public
        assert live.k == replace(knowledge, hosted=search.public)
        with pytest.raises(ValueError, match="independent"):
            screen.encode(live.k, live.public)


def test_changed_decisions_source_and_policy_are_rejected(tmp_path, monkeypatch, book):
    path = tmp_path / "copy.json"
    path.write_bytes(screen.FILE.read_bytes() + b" ")
    with monkeypatch.context() as m:
        m.setattr(screen, "FILE", path)
        with pytest.raises(ValueError, match="decisions changed"):
            screen.read(book.pack)
    p = book.pack
    app = next(iter(p.games))
    title = p.catalog[app].model_copy(update={"title": "Changed name"})
    with pytest.raises(ValueError, match="Recheck"):
        screen.read(replace(p, catalog={**p.catalog, app: title}))
    with monkeypatch.context() as m:
        m.setattr(screen, "INPUTS", screen.INPUTS[:-1])
        with pytest.raises(ValueError, match="Recheck"):
            screen.read(p)


def test_public_egress_rechecks_even_when_keys_are_pinned(knowledge, monkeypatch):
    key = next(k for k, r in knowledge.index.items() if r.admission == "snapshot")
    private = next(k for k, r in knowledge.index.items() if r.admission == "local_review")
    with closing(finder.Search(replace(knowledge, hosted=frozenset([key, private])))) as s:
        with pytest.raises(ValueError, match="eligible"):
            s.model_rows((private,))
        monkeypatch.setattr(finder, "outside_ok", lambda title, text: False)
        with pytest.raises(ValueError, match="eligible"):
            s.model_rows((key,))
    smaller = replace(knowledge, index={}, hosted=frozenset([key]))
    with closing(finder.Search(smaller)) as s:
        assert not s.public


def test_actual_stdio_receipt_cannot_reassign_a_citation(monkeypatch, knowledge):
    monkeypatch.setattr(hosted, "load", lambda: knowledge)
    doc = read(hosted.HERE / "hosted.json")
    assert hosted.verify(doc)["cited_by_writer"] == 2
    doc["reply"]["writer"]["cited_keys"].append("another-game")
    with pytest.raises(ValueError, match="match"):
        hosted.verify(doc)
