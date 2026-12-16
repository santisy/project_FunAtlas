"""Check replay, transport holds, source masking and the intersection of the three readers."""

import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from funatlas.flash import FlashHTTPError
from research.data_recovery import constraints, precision, reread, transport
from research.data_recovery.cards import Card
from research.data_recovery.reading import Item
from research.data_recovery.receipts import Cache
from scripts.studio.field import decision_ledger as ledger
from scripts.studio.field.decision_cloud import CloudError
from scripts.studio.field.decision_screen import message

SOURCE = Item("item", "The ferryman takes a coin whenever you cross the bay in bad weather.")
CARD = Card(
    statement="One player says that sailing across the bay in poor weather costs a coin.",
    mode="rule",
    mechanic="ferry fare",
    topics=["economy"],
)
SCORES = dict(
    topic=dict(economy=0.25), mode=dict(rule=0.25), scope={"pass": 0.65}, value={"pass": 0.70}
)


@pytest.mark.parametrize(
    "err", [RuntimeError("DeepSeek network failure (ConnectError)"), FlashHTTPError(503)]
)
def test_failed_request_keeps_receipt_and_cannot_be_repeated(tmp_path, err):
    fake = Mock()
    fake.measure.side_effect = err
    path = tmp_path / "safe" / "responses.sqlite"
    body = constraints.writer_request(SOURCE)
    values = []
    for client in (fake, fake, None):
        session = transport.ReservedFlash(Cache(client, path))
        with pytest.raises(transport.Unresolved) as caught:
            session.get("literal-claim", body)
        values.append(caught.value.info)
    assert values[0] == values[1] == values[2]
    assert values[0]["stage"] == "literal-claim"
    fake.measure.assert_called_once()
    with pytest.raises(ValueError, match="digest"):
        session.get("clause-review", body)


@pytest.mark.parametrize(
    "err",
    [
        FlashHTTPError(401),
        RuntimeError("Daily Flash budget reached."),
        RuntimeError("Different model"),
    ],
)
def test_configuration_errors_cannot_pass_as_holds(tmp_path, err):
    cache = Cache(Mock(), tmp_path / "safe" / "ledger.sqlite")
    cache.meter.measure.side_effect = err
    with pytest.raises(RuntimeError) as caught:
        transport.ReservedFlash(cache).get("literal-claim", constraints.writer_request(SOURCE))
    assert caught.value is err


def test_decision_transport_keeps_maximum_and_cannot_resubmit(tmp_path):
    path = tmp_path / "safe" / "account.sqlite"
    ledger.initialize(path)
    db = ledger.Ledger(path)
    client = Mock()
    client.decide.side_effect = CloudError(0, "TRANSPORT_UNRESOLVED")
    body = message(SOURCE.passage)
    for connection in (client, client, None):
        with pytest.raises(transport.Unresolved) as err:
            transport.ReservedDecision(db).call("blind-index", body, connection)
        assert err.value.info["stage"] == "blind-index"
    client.decide.assert_called_once()
    assert db.summary()["status"] == {"unsettled": 1}
    assert db.summary()["upper_usd"] == ledger.usd(ledger.MAX_INPUT)


@pytest.mark.parametrize(
    "err",
    [
        ledger.BudgetStop("limit"),
        CloudError(0, "ADC_LOGIN_REQUIRED"),
        CloudError(401, "UNAUTHORIZED"),
        ValueError("bad usage"),
    ],
)
def test_budget_authorization_and_integrity_stop_the_job(err):
    account = Mock()
    account.call.side_effect = err
    with pytest.raises(type(err)) as caught:
        transport.ReservedDecision(account).call("blind-index", message(SOURCE.passage))
    assert caught.value is err
    account.db.assert_not_called()


def test_prior_statements_never_reach_a_writer_or_an_independent_reader():
    bad = Item("x", SOURCE.passage, "An old proposal from the recovery pool.")
    for call in (constraints.writer_request, constraints.pilot_request, precision.writer_request):
        with pytest.raises(ValueError):
            call(bad)
        assert json.loads(call(SOURCE)["messages"][1]["content"]) == {"passage": SOURCE.passage}
    with pytest.raises(ValueError):
        reread.request(bad, CARD)
    data = json.loads(reread.request(SOURCE, CARD)["messages"][1]["content"])
    assert data == dict(passage=SOURCE.passage, claim=CARD.statement, feature=CARD.mechanic)


@pytest.mark.parametrize(
    "raw,decision",
    [
        ('{"mode":"rule","topics":["economy"]}', "ok"),
        ('{"mode":"rule","topics":["position","economy"]}', "ok"),
        ('{"mode":"played","topics":["economy"]}', "mode"),
        ('{"mode":"rule","topics":["other"]}', "topic"),
        ('{"mode":"rule","topics":["loss","other"]}', "schema"),
        ('{"reject":"ambiguous"}', "ambiguous"),
        ('{"reject":"ok"}', "schema"),
        ('{"mode":"rule","mode":"played","topics":["economy"]}', "schema"),
        ('{"mode":"rule","topics":["economy","economy"]}', "schema"),
        ('{"mode":"rule","topics":["economy"],"extra":1}', "schema"),
        ('{"mode":"rule","topics":[{}]}', "schema"),
        ('{"mode":"rule","topics":"economy"}', "schema"),
        ("null", "schema"),
    ],
)
def test_rereading_rejects_ambiguous_and_broken_structures(raw, decision):
    assert reread.parse(raw, CARD)["decision"] == decision


@pytest.mark.parametrize("category", list(SCORES))
def test_classifier_thresholds_and_second_reader(monkeypatch, category):
    assert precision.classification(SCORES, CARD) == "review"
    assert precision.classification(None, CARD) == "no-scores"
    broken = {**SCORES, category: {k: v - 0.0001 for k, v in SCORES[category].items()}}
    mock = Mock(return_value={"scores": broken})
    monkeypatch.setattr(constraints.blind_index, "read", mock)
    review = Mock(return_value=dict(decision="ok"))
    monkeypatch.setattr(reread, "read", review)
    entry = dict(proposal=CARD.model_dump(), outcome="review", key="item")
    assert constraints.finish(None, None, None, SOURCE, entry)["outcome"] == "low-" + category
    review.assert_not_called()
    mock.return_value = {"scores": SCORES}
    assert constraints.finish(None, None, None, SOURCE, entry)["checked"] == CARD.model_dump()
    review.return_value = dict(decision="relation")
    assert "checked" not in constraints.finish(None, None, None, SOURCE, entry)
    assert "checked" not in entry


def test_holds_are_never_offered_as_accepted_grades(monkeypatch):
    monkeypatch.setattr(transport, "read_screened", lambda *a: SOURCE)
    frozen = {"key": "item", "draft": "proposed", "proposal": CARD.model_dump()}
    monkeypatch.setattr(constraints, "draft", lambda *a: frozen)
    failed = transport.Unresolved("clause-review", "c" * 64, "unsettled")
    monkeypatch.setattr(constraints, "verify", Mock(side_effect=failed))
    outcome = transport.assess(None, None, None, {"request": "a" * 64})
    assert outcome["hold"] == failed.info
    assert outcome["outcome"] == "transport" and "checked" not in outcome
    assert outcome["proposal"] == CARD.model_dump()


def test_draft_requires_literal_anchors_and_a_complete_schema():
    fields = dict(
        operation="takes a coin",
        consequence="cross the bay",
        rule="sailing across the bay in poor weather costs a coin",
        mechanic="ferry fare",
        topic="economy",
    )

    def draft(data):
        session = Mock()
        session.get.return_value = SimpleNamespace(
            finish="stop", content=json.dumps(data), input_sha256="a" * 64
        )
        return constraints.draft(session, SOURCE)

    assert draft(fields)["proposal"] == CARD.model_dump()
    assert draft(dict(fields, operation="refunds a coin"))["draft"] == "witness"
    assert draft(dict(fields, rule="One player says that " + fields["rule"]))["draft"] == "shape"
    assert draft({"rule": fields["rule"]})["draft"] == "schema"
