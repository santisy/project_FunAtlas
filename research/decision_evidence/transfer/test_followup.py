"""Protocol and failure tests for the selection and application follow-ups."""

import json
from types import SimpleNamespace

import pytest

from funatlas.flash import request_digest
from funatlas.studio.billing import reserved
from research.evidence_loop.meter import Tape

from .. import meter
from ..common import ask
from ..metrics import resolve
from .continuation import missing
from .full_fit import choices
from .outcome_scores import second_reader
from .outcomes import request, sides
from .replicate_scores import bad_conflict, case_scores


@pytest.mark.parametrize("stage", ["extract-turn", "verify-turn"])
@pytest.mark.parametrize(
    "text",
    [
        "Thx Player!",
        "Ｔｈｘ Player!",
        "suggested by a friend",
        "@someone",
        "New card. ~ Example",
        "New card. Cheers",
        "New card. Example & Example",
    ],
)
def test_credits_never_leave_the_study(tmp_path, monkeypatch, stage, text):
    monkeypatch.delenv("FUNATLAS_DAILY_CNY", raising=False)
    monkeypatch.setattr(meter, "STORE", tmp_path / "proof")
    db = tmp_path / "journal.sqlite"
    client = SimpleNamespace(complete=lambda body: pytest.fail("Uncleared material"))
    study = meter.Study(client, db)
    source = {"before": "Updated yesterday", "span": "Firing costs two stars."}
    body = ask("test", dict(published="Fire on your own turn", source=source), 50)
    meter.screen_passage(stage, body)
    source["after"] = text
    with pytest.raises(ValueError, match="credit"):
        study.measure(stage, ask("test", dict(published="Alternating turns", source=source), 50))
    assert not meter.audit(db)


def test_transport_interruption_is_accounted_once(tmp_path, monkeypatch):
    monkeypatch.delenv("FUNATLAS_DAILY_CNY", raising=False)
    monkeypatch.setattr(meter, "STORE", tmp_path / "proof")
    calls = []

    def disconnected(body):
        calls.append(request_digest(body))
        raise OSError("Connection dropped")

    db = tmp_path / "journal.sqlite"
    study = meter.Study(SimpleNamespace(complete=disconnected), db)
    body = ask("test", dict(material="Unmodified"), 42)
    key, amount = request_digest(body), reserved(body)
    folder = meter.STORE / "apply" / key
    with pytest.raises(OSError):
        Tape(folder, "apply", study).answer("turn", body)
    with pytest.raises(RuntimeError):
        Tape(folder, "apply", study).answer("turn", body)
    assert calls == [key]
    with pytest.raises(ValueError, match="Uncertain"):
        meter.audit(db)
    lost = missing("apply", {"q": body}, path=db, ledger=meter.STORE)
    assert lost == {key: amount}
    assert len(meter.audit(db, retained=[("apply", key, amount)])) == 1
    with pytest.raises(ValueError):
        meter.audit(db, retained=[("apply", key, amount + 1)])
    with pytest.raises(ValueError):
        missing("apply", {}, path=db, ledger=meter.STORE)
    (folder / "00.pending").write_text("{}", encoding="utf8")
    with pytest.raises(ValueError):
        missing("apply", {"q": body}, path=db, ledger=meter.STORE)


def test_no_backfill_or_generated_bridge_in_maker():
    docs = {"first": {"allowed": False}, "second": {"allowed": True}}
    pools = {"q": {m: ["first", "second"] for m in ("literal", "planned")}}
    picks = {"q": {"literal": {"key": None}, "planned": {"key": "second"}}}
    updates = {"q": {"extended": {"key": None}}}
    result = choices(pools, picks, updates, docs)["q"]
    assert result["literal"] is None and result["review_literal"] is None
    assert result["planned"] is None and result["review_planned"] == "second"
    doc = dict(report="A player reports a delay.", bridge="private", grade="private")
    case = dict(question="Change the queue?", reports={"selected": doc}, private="private")
    body = request(case, "selected")
    assert json.loads(body["messages"][1]["content"]) == {
        "project": case["question"],
        "reports": [doc["report"]],
    }
    assert "private" not in json.dumps(body)


def test_order_conflict_tie_and_dissent_are_distinct():
    for other in ("unaided", "first"):
        assert sides("task", other, 1) == sides("task", other, 0)[::-1]
        good = dict(choice="selected", issues=[], conflict=False)
        bad = dict(good, issues=["selected"])
        row = resolve([bad, good], other, "selected")
        assert row["outcome"] == "tie" and not row["issue"]
        assert resolve([bad, bad], other, "selected")["issue"]
        assert resolve([good, None], other, "selected")["outcome"] == "missing"
        assert resolve(["identical"], other, "selected")["delta"] == 0
    rows = [
        dict(first={"outcome": a}, independent=dict(other="first", winner=b))
        for a, b in [("win", "selected"), ("win", "first"), ("loss", "tie"), ("tie", "tie")]
    ]
    counts = second_reader(rows)
    assert (counts["n"], counts["both_decisive"], counts["agree"]) == (4, 2, 1)


def test_title_accuracy_requires_all_three_labels():
    correct = ["open", "conflict", "support"]
    wrong = ["conflict", "support", "support"]
    row = dict(expected=correct, writer=correct, direct=wrong, scope=correct, coexist=correct)
    scores = case_scores([row])["methods"]
    assert (scores["direct"]["titles"], scores["scope"]["titles"]) == (0, 1)
    assert scores["direct"]["false_approvals"] == 1
    assert bad_conflict(row, "direct") and not bad_conflict(row, "scope")
