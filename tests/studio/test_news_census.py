"""The follow-up cannot replace a negative vote in the original sample."""

from collections import Counter

import pytest

from research.data_recovery import news_census, public_audit


def test_fresh_readers_get_all_remaining_approvals_and_fresh_controls():
    rows = {
        str(n): dict(
            proposal="1" if n < 784 else "0",
            a_support="0" if n % 10 == 0 else "-",
            outcome="supported" if n < 626 else "topic",
        )
        for n in range(860)
    }
    panels = news_census.groups(rows)
    assert panels == news_census.groups(dict(reversed(list(rows.items()))))
    assert max(map(len, panels.values())) <= 240
    sample = [uid for panel in panels.values() for uid in panel]
    assert len(sample) == len(set(sample))
    assert not any(int(uid) % 10 == 0 or int(uid) >= 784 for uid in sample)
    assert Counter(rows[uid]["outcome"] for uid in sample) == {"supported": 563, "topic": 112}
    yes = (1, 1, 1, 1, 1)
    no = (1, 1, 0, 1, 0)
    decisions = {uid: (yes, no if uid == "1" else yes) for uid in sample}
    raw = news_census.table(decisions)
    grades = public_audit.parse_table(raw, news_census.FIELDS)
    passed, stats = news_census.extend(rows, grades, {"0": "paired"})
    assert len(passed) == 563 and "0" in passed and "1" not in passed
    assert not any(int(uid) >= 626 for uid in passed)
    assert stats["candidate"]["all_three"]["both_yes"] == 562
    with pytest.raises(ValueError, match="population"):
        news_census.extend(rows, dict(grades, unexpected=grades["1"]), {})
    with pytest.raises(ValueError, match="replacement"):
        news_census.extend(rows, grades, {"1": "paired"})


def test_no_approvals_never_rescues_a_held_record():
    rows = {"one": dict(proposal="1", outcome="phase", a_support="-")}
    assert news_census.groups(rows) == {}
    assert news_census.extend(rows, {}, {}) == ({}, {})
