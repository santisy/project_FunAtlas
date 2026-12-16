"""The integrity probe must not disclose raw text or replace unresolved sample members."""

import json
from dataclasses import replace
from types import SimpleNamespace

import pytest

from scripts.studio.field import source_check
from tests.studio.test_v4_field import TEXT, fragment


def test_source_and_span_must_both_match_before_display():
    item = fragment()
    source, span = item.source, item.span
    assert source_check.match(source, span, [TEXT.encode()]) == {"status": "verified"}
    for values, expected in (([], "missing"), ([b"other"], "changed")):
        assert source_check.match(source, span, values, show=True) == {"status": expected}
    changed = span.model_copy(update={"start": span.start + 1})
    assert source_check.match(source, changed, [TEXT.encode()], show=True) == {
        "status": "span-mismatch"
    }
    found = source_check.match(source, span, [b"other", TEXT.encode()], show=True)
    assert found == {"status": "verified", "excerpt": item.text}


def test_discussions_use_supplied_text_and_never_an_arbitrary_url():
    forum = SimpleNamespace(channel="discussion", wiki=None)
    assert source_check.local_input(forum, "one   \n  two\u00a0three".encode()) == b"one two three"
    assert source_check.local_input(fragment().source, b"one   two") == b"one   two"
    with pytest.raises(ValueError, match="--local"):
        source_check.fetch(None, None, None, forum)


def test_sample_is_repeatable_and_requires_all_dispositions(pack, tmp_path):
    scoped = replace(pack, genres=dict.fromkeys(pack.catalog, "deckbuilder"))
    targets = list(source_check.sample(scoped))
    assert targets and targets == list(source_check.sample(scoped))
    assert len(targets) == len({(r["app"], r["kind"]) for r in targets})
    ledger = tmp_path / "audit.json"
    rows = [dict(**r, checked="2099-01-01T00:00:00+00:00", status="missing") for r in targets]

    def write():
        ledger.write_text(
            json.dumps(dict(dataset=pack.revision, salt=source_check.SALT, rows=rows))
        )

    write()
    assert source_check.verify(scoped, ledger) == {"missing": len(rows)}
    rows[0]["excerpt"] = "not for publication"
    write()
    with pytest.raises(ValueError):
        source_check.verify(scoped, ledger)
    rows.pop(0)
    write()
    with pytest.raises(ValueError):
        source_check.verify(scoped, ledger)
