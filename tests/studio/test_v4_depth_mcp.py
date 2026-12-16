"""Check the MCP follow-through independently from the local ranking experiment."""

from types import SimpleNamespace

import pytest

from scripts.studio.field import depth_mcp as transport
from scripts.studio.host import digest


@pytest.fixture
def case(monkeypatch):
    pack = SimpleNamespace(apps={"x": 1, "other": 2, "patch": 1})
    item = dict(id="d01", style="named", app=1, key="x")
    filters = dict(limit=8, match="anchored", query="Which error?", channel="review")
    monkeypatch.setattr(transport, "cases", lambda: [(item, filters)])
    monkeypatch.setattr(transport, "edition_id", lambda *_: "edition")
    monkeypatch.setattr(
        transport, "channel_of", lambda _, key: "announcement" if key == "patch" else "review"
    )
    monkeypatch.setattr(
        transport,
        "describe",
        lambda _, edition, keys: SimpleNamespace(
            model_dump=lambda **kw: {"edition": edition, "keys": keys}
        ),
    )
    row = dict(
        id="d01",
        filters=filters.copy(),
        edition="edition",
        keys=["x"],
        position=1,
        results="a" * 64,
        inspection=digest({"edition": "edition", "keys": ["x"]}),
    )
    return pack, row


def test_each_cut_counts_one_hit_and_no_result_counts_as_a_miss(case):
    pack, row = case
    cutoffs = (1, 3, 5, 8)
    assert transport.verify(pack, [row])["anchored"] == dict.fromkeys(cutoffs, 1)
    row.update(keys=[], position=0, inspection=None)
    assert transport.verify(pack, [row])["anchored"] == dict.fromkeys(cutoffs, 0)


@pytest.mark.parametrize(
    "change",
    [
        dict(edition="other"),
        dict(filters={"app": 1}),
        dict(keys=["x", "x"]),
        dict(keys=["other"], position=0),
        dict(keys=["patch"], position=0),
        dict(inspection=None),
        dict(position=0),
    ],
)
def test_unmatched_inspection_scope_and_order_are_rejected(case, change):
    pack, row = case
    with pytest.raises(ValueError, match="MCP"):
        transport.verify(pack, [row | change])


def test_incomplete_and_edited_archives_are_rejected(case, monkeypatch):
    pack, row = case
    with pytest.raises(ValueError):
        transport.verify(pack, [])
    monkeypatch.setattr(transport, "read", lambda _: [row])
    monkeypatch.setattr(transport, "ARCHIVED", digest([row]))
    transport.verify(pack)
    row["results"] = "0" * 64
    with pytest.raises(ValueError, match="log"):
        transport.verify(pack)
