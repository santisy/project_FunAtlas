import pytest

from research.data_recovery import interactions
from research.data_recovery import link_stage as stage
from research.data_recovery.receipts import canonical


def test_masked_links_cover_all_approvals_once_and_cap_withheld():
    verdicts = {f"{k:016x}": "pass" if k < 517 else "veto" for k in range(800)}
    first = stage.split("tail", verdicts)
    ordered = [k for ids in first.values() for k in ids]
    assert len(ordered) == len(set(ordered)) == 517 + 517 // 4
    assert {k for k, v in verdicts.items() if v == "pass"} <= set(ordered)
    assert all(0 < len(ids) <= 240 for ids in first.values())
    assert first == stage.split("tail", dict(reversed(verdicts.items())))
    assert first != stage.split("earlier", verdicts)
    assert stage.split("tail", {"a": "veto"}) == {}


@pytest.mark.parametrize("name", ["", "alternate", "reach", "../depth", "breadth-a"])
def test_excluded_frames_are_never_selected(name):
    with pytest.raises(ValueError):
        stage.paths(name)
    with pytest.raises(ValueError):
        stage.split(name, {})


def observation():
    note = "One player says that picking a fig adds a second tray."
    case = dict(cue="picking a fig", result="adds a second tray", type="system")
    link = interactions.parse(note, canonical(case).decode())["link"]
    task = dict(key="demo", note=note, passage="A second tray appears after you pick a fig.")
    result = dict(
        key="demo",
        link=link,
        outcome="supported",
        checks=dict.fromkeys(interactions.CHECKS, "yes"),
        request="a" * 64,
        review="b" * 64,
    )
    return task, result


def test_only_blinded_details_enter_a_packet(tmp_path, monkeypatch):
    monkeypatch.setattr(stage, "ROOT", tmp_path)
    task, result = observation()
    raw, records, packets, exports = stage.prepare("depth", [task], [result], write=True)
    packets_again = stage.prepare("depth", [task], [result])
    assert packets_again == (raw, records, packets, exports)
    entry = packets["links-depth-1"][0]
    assert set(entry) == {"id", "passage", "note", "cue", "result", "type"}
    assert entry["id"] == stage.mask("depth", "demo")
    assert task["note"].encode() not in raw
    assert b"demo" not in raw
    assert exports["links-depth-1"]["count"] == 1


@pytest.mark.parametrize("case", ["reused", "support", "mismatch", "unchecked", "overlap"])
def test_changed_proposals_stop_before_packet(case):
    task, result = observation()
    if case == "support":
        result["checks"]["source"] = "unclear"
    if case == "unchecked":
        del result["checks"]
    if case == "overlap":
        result["link"]["result"] = result["link"]["cue"]
    if case == "mismatch":
        task["key"] = "other"
    count = 2 if case == "reused" else 1
    with pytest.raises(
        ValueError, match=r"Changed interaction|Unexpected record|Incomplete approval"
    ):
        stage.prepare("depth", [task] * count, [result] * count)
