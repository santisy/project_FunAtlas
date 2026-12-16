"""An audit of raw material is independent of whether an extractor produced a label."""

import pytest

from research.data_recovery import tail_sample as tail


def test_deterministic_control_sample_without_drafts(monkeypatch):
    monkeypatch.setattr(tail, "SIZE", 3)
    rows = [
        dict(item=route + str(i), route=route, document=route + "doc" + str(i))
        for i in range(7)
        for route in ("audit", "retain", "defer")
    ]
    chosen = tail.draw(rows)
    assert chosen == tail.draw(rows[::-1])
    assert len(chosen) == 6 and all(len(k) == 16 for k in chosen)
    assert {x["route"] for x in chosen.values()} == {"audit", "retain"}
    with pytest.raises(ValueError):
        tail.draw(rows[:4])
    with pytest.raises(ValueError):
        tail.draw([{**row, "item": "repeated"} for row in rows])


def test_union_and_intersection_are_different_endpoints(monkeypatch):
    monkeypatch.setattr(tail, "SIZE", 2)
    data = [
        ("one", "audit", "noise", "noise"),
        ("two", "audit", "noise", "uncertain"),
        ("three", "retain", "useful", "useful"),
        ("four", "retain", "useful", "uncertain"),
    ]
    summary = tail.summarize(data)
    assert summary["audit"]["both_noise"]["count"] == 1
    assert summary["audit"]["agreement"] == 1
    assert summary["retain"]["both_useful"]["count"] == 1
    assert summary["retain"]["either_useful"]["count"] == 2
    with pytest.raises(ValueError):
        tail.summarize(data[:-1])
