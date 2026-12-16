"""Offline tests of the paired, route-masked announcement study."""

import json
from types import SimpleNamespace

import pytest

from research.data_recovery import news_draw

CHANGE = dict(
    topic="economy",
    phase="play",
    operator="price",
    statement="The harbor now charges two tokens for each bale of wool.",
)


def test_pilot_reads_every_pass_and_caps_the_held_study():
    pool = {str(i): i < 481 for i in range(550)}
    for part, eligible, control in (("pilot", 481, 32), ("confirmation", 200, 40)):
        panels = news_draw.groups(part, pool)
        assert panels == news_draw.groups(part, dict(reversed(list(pool.items()))))
        assert all(1 <= len(p) <= 240 for p in panels.values())
        keys = [uid for p in panels.values() for uid in p]
        assert len(set(keys)) == len(keys) == eligible + control
        assert sum(pool[uid] for uid in keys) == eligible


def test_reader_cannot_see_another_verdict_or_the_selection():
    fragment = SimpleNamespace(
        key="test-item",
        game="Harbor",
        heading="Update",
        text="We changed the toll for wool.",
        stratum="patch",
        source=SimpleNamespace(channel="announcement"),
    )
    row = dict(
        key=fragment.key, proposal=CHANGE, route="prioritize", outcome="supported", proof=["secret"]
    )
    packets, passed = news_draw.prepare("pilot", [fragment], [row])
    other, failed = news_draw.prepare(
        "pilot", [fragment], [dict(row, outcome="topic", route="retain")]
    )
    assert packets == other and passed != failed
    public = json.dumps(packets)
    assert all(term not in public for term in ("supported", "prioritize", "test-item", "secret"))
    with pytest.raises(ValueError, match="repeated"):
        news_draw.prepare("pilot", [fragment] * 2, [row] * 2)


def test_grades_require_exact_pairing_and_order(tmp_path, monkeypatch):
    monkeypatch.setattr(news_draw, "ROOT", tmp_path)
    study = "news-pilot-1"
    dest = tmp_path / "audit" / study
    dest.mkdir(parents=True)
    packet = {study: [dict(id="a1"), dict(id="a2")]}
    header = "id\tsupport\tuseful\tfields\treason\n"
    a = "a1\t1\t1\t1\tThe trade is specific\n"
    b = "a2\t1\t1\t0\tThe phase is unknown\n"
    (dest / "a.tsv").write_text(header + a + b)
    (dest / "b.tsv").write_text(header + b + a)
    with pytest.raises(ValueError, match="order"):
        news_draw.readings(packet)
    (dest / "b.tsv").write_text(header + a + b)
    votes, hashes = news_draw.readings(packet)
    assert len(hashes) == 2 and votes["a1"][0][-1] and not votes["a2"][1][-1]
