from types import SimpleNamespace

import pytest

from research.data_recovery import personal_reader as reader
from research.data_recovery import personal_trial as trial
from research.data_recovery import player_action, transport
from research.data_recovery.reading import Item
from research.data_recovery.receipts import canonical

ITEM = Item("no-key-to-model", "进入雨季，木桥不能用了，我改走索道。")
EXAMPLE = dict(
    statement="One player took the cable car when the footbridge closed for the rainy season.",
    condition="when the footbridge closed for the rainy season",
    response="took the cable car",
    source_action="我改走索道",
    source_trigger="进入雨季，木桥不能用了",
    mechanic="seasonal bridge closures",
)
OK = dict.fromkeys(reader.CHECKS, True) | dict(topic="position")


def run(draft=EXAMPLE, verdict=OK, finish="stop", hold=None):
    calls = []

    def get(stage, body):
        assert ITEM.key not in canonical(body).decode()
        assert body["reasoning_effort"] == "low"
        assert stage == ("personal-check" if calls else "personal-draft")
        calls.append(stage)
        if hold == stage:
            raise transport.Unresolved(stage, "f" * 64, "unsettled")
        return SimpleNamespace(
            input_sha256=str(len(calls)) * 64,
            finish=(finish if len(calls) > 1 else "stop"),
            content=canonical(draft if len(calls) == 1 else verdict).decode(),
        )

    return reader.read(SimpleNamespace(get=get), ITEM), calls


def test_both_receipts_and_exact_original_anchors_are_required():
    row, calls = run()
    assert len(calls) == 2
    assert row["outcome"] == "supported" and row["review"] != row["request"]
    assert reader.episode_reader.evidence(ITEM.passage, row) == dict(EXAMPLE, passage=ITEM.passage)
    for name in reader.CHECKS:
        assert run(verdict=OK | {name: False})[0]["outcome"] == "check-" + name


@pytest.mark.parametrize(
    "change", [dict(topic=[]), dict(topic="none"), dict(actor=1), dict(action=True), dict(extra=1)]
)
def test_every_unparseable_review_is_held(change):
    assert run(verdict=OK | change)[0]["outcome"] == "invalid-check"


def test_vetoes_are_not_counted_as_skips_or_success():
    assert run(verdict=OK | dict(topic=None))[0]["outcome"] == "no-topic"
    assert run(finish="length")[0]["outcome"] == "invalid-check"
    assert run(draft={"skip": True})[1] == ["personal-draft"]
    assert run(draft=EXAMPLE | dict(source_action="我走路"))[1] == ["personal-draft"]
    for stage in ("personal-check", "personal-draft"):
        row, _ = run(hold=stage)
        assert row["outcome"] == "transport" and row["hold"]["stage"] == stage
        assert ("request" in row) == (stage == "personal-check")


def test_diagnostic_and_third_person_passages_are_excluded_before_model_calls():
    def ref(i):
        return dict(
            cohort="candidate",
            pool="older",
            route="retain",
            language="english",
            span=str(i),
            document=str(i),
        )

    def resolve(row):
        return {
            "passage": {
                "1": "The switch fell.",
                "2": "I waited after the signal.",
                "3": "I tried again.",
            }[row["document"]]
        }

    kept, removed = trial.select(
        [ref(i) for i in range(4)], {player_action.rank("mask", "0")[:16]}, resolve
    )
    assert removed == dict(diagnostic=1, other=1)
    assert kept == [("linked-cue", ref(2)), ("person", ref(3))]
    with pytest.raises(ValueError):
        trial.select([ref(3), ref(3)], set(), resolve)
    for change in (dict(cohort="development"), dict(pool="recover"), dict(route="prioritize")):
        with pytest.raises(ValueError):
            trial.select([ref(3) | change], set(), resolve)
