"""The additional passage must be new and each reader must see only one side."""

from collections import Counter

import pytest

from research.data_recovery import window_audit as audit
from research.data_recovery import window_draw as draw
from research.data_recovery.older_queue import Mask
from research.data_recovery.receipts import digest


def original(text="资源不足", start=2):
    raw = text.encode()
    return dict(
        span=dict(start=start, end=start + len(raw), sha256=digest(raw)),
        source=dict(key="g1-r123456789abcde"),
        passage=text,
    )


def test_boundary_and_first_person_are_checked_in_utf8_bytes():
    first = original()
    mask = Mask()
    end = first["span"]["end"]
    cue = "因为金币不够，我改用另一条路线。"
    assert draw.option(first, end - 1, cue, mask) is None
    assert draw.option(first, end, "Every move costs one coin.", mask) is None
    group, second = draw.option(first, end, cue, mask)
    assert group == "cue" and second["span"]["end"] == end + len(cue.encode())
    assert second["key"].endswith("-" + digest(cue.encode())[:10])
    assert first["passage"] == "资源不足"
    mask.reserve(cue, second["span"]["sha256"])
    assert draw.option(first, end, cue, mask) is None
    assert draw.option(first, end, "I liked the patterns.", mask)[0] == "person"


def test_passages_are_unique_and_ranking_is_independent_of_iteration_order():
    first = original()
    cue = draw.option(first, 41, "When the path closed I tried the ladder.", Mask())
    other = draw.option(first, 50, "I really like the music.", Mask())
    options = {"a": [other, cue], "b": [cue], "c": [other, cue]}
    before = draw.choose(options, Mask())
    after = draw.choose({k: list(reversed(v)) for k, v in reversed(options.items())}, Mask())
    assert before == after
    assert len(before["cue"]) == len(before["person"]) == 1
    cue[1]["passage"] = "rewritten"
    with pytest.raises(ValueError, match="Changed passage"):
        draw.choose(options, Mask())


def test_packets_are_balanced_within_strata_without_repeated_sources():
    groups = {}
    source = {}
    for g in draw.GROUPS:
        groups[g] = {}
        for i in range(8):
            uid = f"{g}-{i}"
            groups[g][uid] = dict(passage=f"second {uid}")
            source[uid] = (dict(app=i, language="english"), original(f"first {uid}"))
    panels, cases, selected = draw.split(groups, source, 6)
    assert len(cases) == len(selected) == 12
    index = {item["id"]: name for name, items in panels.items() for item in items}
    assert len(index) == 24
    assert all(index[r["original"]] != index[r["additional"]] for r in cases)
    assert set(Counter((r["group"], index[r["original"]]) for r in cases).values()) == {3}
    assert draw.split(groups, source, 6) == (panels, cases, selected)
    with pytest.raises(ValueError, match="Insufficient"):
        draw.split(groups, source, 9)


def test_source_grades_reject_missing_rows_and_implications():
    headings = b"id\taction\tresponse\treason\n"
    valid = headings + b"abc\t1\t0\tA concrete action only\n"
    assert audit.grades(valid, ["abc"]) == {"abc": "10"}
    with pytest.raises(ValueError, match="reordered"):
        audit.grades(valid, ["xyz", "abc"])
    with pytest.raises(ValueError, match="requires an action"):
        audit.grades(headings + b"abc\t0\t1\tNo corresponding action here\n", ["abc"])


def test_a_split_grade_cannot_trigger_a_follow_up():
    lines = ["\t".join(audit.HEADER)]
    for g, group in enumerate(draw.GROUPS):
        for i in range(10):
            final = "10" if g == 1 and i == 9 else "11"
            lines.append(f"{10 * g + i:016x}\t{i:016x}\tenglish\t{group}\t00\t10\t11\t{final}")
    raw = ("\n".join(lines) + "\n").encode()
    results = audit.summarize(raw, 10)
    assert results["cue"]["follow_up"] is True
    assert results["person"]["follow_up"] is False
    assert results["person"]["response"]["gains"] == 9
    assert results["person"]["response"]["split"]["additional"] == 1
    assert results["person"]["action"]["split"]["original"] == 10
    with pytest.raises(ValueError, match="Invalid sample composition"):
        audit.summarize(raw.replace(b"person", b"cue", 1), 10)


def test_public_replay_does_not_require_private_documents():
    results = audit.run()
    for group in results["groups"].values():
        for name in audit.ENDPOINTS:
            r = group[name]
            assert sum(r[k] for k in ("gains", "losses", "both", "neither")) == group["n"]
            assert 0 <= r["p_exact_two_sided"] <= 1
    assert "reason" not in audit.VOTES.read_text()
    assert "passage" not in audit.VOTES.read_text()
