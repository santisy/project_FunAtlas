"""Keep the historical sample closed and independently reproducible from masked votes."""

from collections import Counter

import pytest

from research.data_recovery import news_recheck_draw as draw
from research.data_recovery import public_audit
from research.data_recovery.receipts import digest


def test_draw_is_complete_opaque_and_independent_of_input_order():
    values = [draw.identifier(digest(str(i).encode())[:16]) for i in range(540)]
    panels = draw.groups(values)
    assert panels == draw.groups(reversed(values))
    assert [len(ids) for ids in panels.values()] == [180, 180, 180]
    assert Counter(k for ids in panels.values() for k in ids) == Counter(values)
    for n in (1, 240, 241, 480, 481):
        assert all(0 < len(ids) <= 240 for ids in draw.groups(values[:n]).values())
    with pytest.raises(ValueError):
        draw.groups([values[0], *values])
    with pytest.raises(ValueError):
        draw.groups([])


def test_public_draw_includes_every_control_without_using_private_inputs(monkeypatch):
    def private(*_args, **_kwargs):
        pytest.fail("Attempted to read private material")

    monkeypatch.setattr(draw.format_trial, "run", private)
    monkeypatch.setattr(draw.news_inventory, "candidates", private)
    monkeypatch.setattr(draw.news_draw, "readings", private)
    approved = draw.public()
    rows = public_audit.parse_table(draw.FRAME.read_bytes(), draw.FIELDS)
    assert len(rows) == 621
    assert len(approved) == 540
    first = {
        uid
        for uid, (_, previous, _) in approved.items()
        if draw.unanimous(public_audit.score_pair(previous))
    }
    assert len(first) == 451
    assert len(set(approved) - first) == 89
    for ids in draw.groups(approved).values():
        assert {rows[uid]["part"] for uid in ids} == set(draw.COUNTS)
        assert {uid in first for uid in ids} == {True, False}
    assert all(r["id"] != r["prior"] != r["initial"] for r in rows.values())


@pytest.mark.parametrize(
    "mutation", ["drop", "repeat", "wrong-study", "other-mask", "binding", "crlf"]
)
def test_changed_frame_never_replays(monkeypatch, tmp_path, mutation):
    raw = draw.FRAME.read_bytes()
    rows = public_audit.parse_table(raw, draw.FIELDS)
    key, other = list(rows)[:2]
    if mutation == "drop":
        del rows[key]
    elif mutation == "repeat":
        rows[key]["initial"] = rows[other]["initial"]
    elif mutation == "wrong-study":
        rows[key]["part"] = "pilot"
    elif mutation == "other-mask":
        rows[key]["prior"] = rows[other]["prior"]
    elif mutation == "binding":
        rows[key]["binding"] = "f" * 64
    raw = draw.table(rows)
    path = tmp_path / "frame.tsv"
    path.write_bytes(raw.replace(b"\n", b"\r\n") if mutation == "crlf" else raw)
    monkeypatch.setattr(draw, "FRAME", path)
    with pytest.raises(ValueError):
        draw.public()
