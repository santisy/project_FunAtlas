from types import SimpleNamespace

import pytest

from research.data_recovery import episode_reader as reader
from research.data_recovery.reading import Item
from research.data_recovery.receipts import canonical
from research.data_recovery.transport import Unresolved

PASSAGE = "The pond froze so I switched to taking the bus."
PROPOSAL = dict(
    response="using a bus",
    condition="when the pond froze over",
    mechanic="pond freezing",
    source_action="I switched to taking the bus",
    source_trigger="pond froze",
)


def parse(passage=PASSAGE, **changes):
    return reader.parse(passage, canonical(PROPOSAL | changes).decode())


def test_actual_action_has_two_separate_bounded_anchors():
    record = parse()
    assert record["outcome"] == "proposed"
    evidence = reader.evidence(PASSAGE, record)
    assert evidence["source_action"] == PROPOSAL["source_action"]
    assert evidence["source_trigger"] == PROPOSAL["source_trigger"]
    assert evidence["statement"] == "One player reports using a bus when the pond froze over."


def test_utf8_offsets_preserve_the_original_language():
    text = "后来池塘结冰了，所以我改乘巴士。"
    result = parse(text, source_action="我改乘巴士", source_trigger="池塘结冰")
    assert reader.evidence(text, result)["source_action"] == "我改乘巴士"


@pytest.mark.parametrize(
    ("edited", "outcome"),
    [
        (dict(response="could take the bus"), "shape"),
        (dict(condition="the game was too hard"), "shape"),
        (dict(source_trigger="switched to"), "anchors"),
        (dict(source_action="I walked"), "anchors"),
        (dict(mechanic="my game"), "unsafe"),
        (dict(mechanic="over 99 tickets"), "unsafe"),
        (dict(mechanic="Help <b>"), "shape"),
        (dict(response="trying a new route. They missed a train"), "shape"),
        (dict(meta="irrelevant"), "schema"),
        (dict(source_action=4), "schema"),
    ],
)
def test_missing_or_unsafe_roles(edited, outcome):
    assert parse(**edited)["outcome"] == outcome


def test_ambiguous_original_is_never_admitted():
    assert parse(PASSAGE + " The pond froze twice.")["outcome"] == "anchors"
    assert parse(PASSAGE.replace("I ", ""))["outcome"] == "shape"
    assert reader.parse(PASSAGE, '{"skip":1}')["outcome"] == "schema"
    assert reader.parse(PASSAGE, '{"skip":true}')["outcome"] == "skipped"


class Cache:
    def __init__(self, checks, finish="stop"):
        self.checks = checks
        self.finish = finish

    def get(self, stage, body):
        if stage == "episode-write":
            assert "baseline" not in str(body)
            return SimpleNamespace(
                input_sha256="1" * 64, finish="stop", content=canonical(PROPOSAL).decode()
            )
        assert stage == "episode-check"
        if self.checks is None:
            raise Unresolved(stage, "2" * 64, "unsettled")
        return SimpleNamespace(
            input_sha256="2" * 64, finish=self.finish, content=canonical(self.checks).decode()
        )


def test_requires_every_answer_and_distinguishes_transport():
    item = Item("local", PASSAGE)
    checks = dict.fromkeys(reader.CHECKS, "yes")
    assert reader.examine(Cache(checks), item)["outcome"] == "supported"
    for name in checks:
        assert reader.examine(Cache(checks | {name: "unclear"}), item)["outcome"] == "check-" + name
    assert reader.examine(Cache({"actor": "yes"}), item)["outcome"] == "incomplete-review"
    assert reader.examine(Cache(checks, "length"), item)["outcome"] == "incomplete-review"
    assert reader.examine(Cache(None), item)["outcome"] == "transport"
    with pytest.raises(ValueError):
        reader.examine(Cache(checks), Item("local", PASSAGE, "Previously drawn card."))
