from types import SimpleNamespace

import pytest

from research.data_recovery import episode_reader
from research.data_recovery import episode_revision as revised
from research.data_recovery.reading import Item
from research.data_recovery.receipts import canonical

TEXT = "进入雨季，木桥不能用了，我改走索道。"
ACCOUNT = dict(
    statement="One player took the cable car when the footbridge closed for the rainy season.",
    condition="when the footbridge closed for the rainy season",
    response="took the cable car",
    source_action="我改走索道",
    source_trigger="进入雨季，木桥不能用了",
    mechanic="seasonal bridge closures",
)


def test_original_highlights_support_different_word_order_in_english():
    record = revised.parse(TEXT, canonical(ACCOUNT).decode())
    assert record["outcome"] == "proposed"
    assert episode_reader.evidence(TEXT, record) == dict(**ACCOUNT, passage=TEXT)


@pytest.mark.parametrize(
    "values",
    [
        dict(response="took the cable car when"),
        dict(condition="took the cable car"),
        dict(condition="when the river flooded"),
        dict(response="took"),
        dict(source_trigger="木桥不能用了，我"),
        dict(source_action="walked"),
        dict(mechanic="100 seasonal closures"),
        dict(extra=True),
    ],
)
def test_invalid_pairs_are_withheld(values):
    assert "proposal" not in revised.parse(TEXT, canonical(ACCOUNT | values).decode())


def test_question_stays_fixed_under_the_review_change():
    item = Item("local", TEXT)
    proposal = dict(
        key=item.key, request="1" * 64, **revised.parse(TEXT, canonical(ACCOUNT).decode())
    )

    def get(stage, body):
        assert stage == "episode-short" and body["thinking"]["type"] == "disabled"
        assert body["messages"][0]["content"] == episode_reader.READER
        assert body["max_tokens"] == 4096
        data = dict.fromkeys(episode_reader.CHECKS, "yes")
        return SimpleNamespace(
            input_sha256="2" * 64, content=canonical(data).decode(), finish="stop"
        )

    checked = revised.inspect(SimpleNamespace(get=get), item, proposal)
    assert checked["proposal"] == proposal["proposal"]
    assert checked["outcome"] == "supported"
