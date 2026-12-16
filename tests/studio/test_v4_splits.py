"""Check the public reconstruction of the private recursive verifier."""

import json
from types import SimpleNamespace

import pytest

from scripts.studio.field.splits import replay, visit


def receipt(key, finish="stop"):
    return {"input_sha256": key, "finish": finish}


def vote(key, answer="yes"):
    return {"verifier": key, "entailment": answer}


def test_entailment_chain_rejects_partial_or_missing_votes():
    with pytest.raises(ValueError, match="own the entire group"):
        list(visit([vote("a"), vote("b")], iter([receipt("a")])))
    with pytest.raises(ValueError, match="terminal receipt"):
        list(visit([vote("a")], iter([receipt("a", "length")])))
    with pytest.raises(ValueError, match="must be split"):
        list(visit([vote("a", "invalid")] * 2, iter([receipt("a")])))
    with pytest.raises(ValueError, match="Missing entailment"):
        list(visit([vote("a")], iter([])))
    with pytest.raises(ValueError, match="Unbound"):
        list(visit([vote("b")], iter([receipt("a")])))


def test_recovery_cost_and_retained_game_counts(tmp_path, monkeypatch):
    # An invalid root can itself finish normally. A later split can fail at a single item.
    receipts = [receipt(k, "length" if k in ("c", "d") else "stop") for k in "abcdef"]
    (tmp_path / "receipts.jsonl").write_text(
        "".join(json.dumps({"entailment": r}) + "\n" for r in receipts)
    )
    (tmp_path / "decisions.tsv").write_text(
        "app\tstage\tkey\talignment\tverifier\tentailment\toutcome\n"
        "1\tsteam\tfirst\tok\tb\tyes\tpublished\n"
        "1\tsteam\tsecond\tok\td\tincomplete\tchallenged\n"
        "1\tsteam\tthird\tok\te\tyes\theld\n"
        "2\tsteam\tfourth\tok\tf\tyes\tpublished\n"
    )
    plans = {
        app: dict(app=app, stage="steam", candidates=n, batches=[], receipt_rows=count)
        for app, n, count in [(1, 3, 5), (2, 1, 1)]
    }
    calls = {r["input_sha256"]: SimpleNamespace(**r) for r in receipts}
    monkeypatch.setattr("scripts.studio.field.splits.priced_units", lambda _: (10, 5))
    rows, summary = replay(tmp_path, plans, calls, set(calls))
    assert [r["key"] for r in rows] == ["first", "second", "third"]
    assert rows[2] == dict(key="third", initial="a", intermediate="c", terminal="e")
    assert summary["initial_cny"] == 0.00000010
    assert summary["retry_only_cny"] == 0.00000020
    assert summary["unresolved_after_retry"] == summary["published_after_retry"] == 1
    assert summary["games_only_with_recovered_notes"] == 1
    assert summary["supported_after_retry"] == 2
    with pytest.raises(ValueError, match="Unreconciled"):
        replay(tmp_path, plans, calls, set(calls) - {"a"})
