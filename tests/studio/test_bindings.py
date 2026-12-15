"""Source verification checks full bytes, exact multibyte fragments and their denominators."""

import json
from hashlib import sha256
from types import SimpleNamespace

import pytest

from funatlas.studio.sources import Source, Span
from scripts.studio.bindings import bind, expected, verify_receipt
from scripts.studio.release import RESULTS


def test_match_recorded_capture(pack):
    audit = json.loads((RESULTS / "ingestion.json").read_bytes())
    result = verify_receipt(pack, audit)
    assert result["sources"]["count"] == len(pack.sources)
    assert result["notes"]["count"] == len(pack.notes)
    assert result["store_fragments"]["count"] > len(pack.proposals)
    audit["notes"]["bytes"] -= 1
    with pytest.raises(ValueError, match="receipt"):
        verify_receipt(pack, audit)


def test_exact_english_capture_and_quarantine():
    body = "One café\nDraw a card."
    data = body.encode()
    fragment = "café"
    source = Source(
        key="sample-en01",
        game="sample",
        channel="review",
        language="english",
        created=100,
        updated=101,
        fetched="2026-12-15T00:00:00Z",
        nbytes=len(data),
        sha256=sha256(data).hexdigest(),
    )
    span = Span(start=4, end=9, sha256=sha256(fragment.encode()).hexdigest())
    note = SimpleNamespace(source=source.key, key="sample-en01-a", span=span)
    pack = SimpleNamespace(sources={source.key: source}, notes={note.key: note}, revision="1" * 64)
    fragments = {"m1-1": span}
    source_row = dict(kind="source", key=source.key, text=body)
    sample_row = dict(kind="store_fragment", key="m1-1", text=fragment)
    stream = [source_row, sample_row]
    assert (
        bind(pack, fragments, stream)
        == bind(pack, fragments, reversed(stream))
        == expected(pack, fragments)
    )
    for bad in [
        stream[:-1],
        stream[1:],
        stream + stream,
        [*stream, sample_row],
        [source_row | dict(text=body + " "), sample_row],
        [source_row, sample_row | dict(text="cafe")],
        [source_row | dict(name="private")],
        [source_row | dict(kind="untrusted")],
    ]:
        with pytest.raises(ValueError):
            bind(pack, fragments, bad)
    note.span = span.model_copy(update={"end": 8})
    with pytest.raises(ValueError, match="span"):
        bind(pack, fragments, stream)
