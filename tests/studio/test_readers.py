"""Synthetic malformed replies exercise validation only. Routing quality uses the frozen ledger."""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import pytest

from funatlas.flash import MODEL, Completion, Usage, payload, request_digest
from funatlas.studio.billing import FINGERPRINT, charged, replayed, reserved, run, spent
from funatlas.studio.reader import challenge, critique, routing, select
from scripts.studio.extract import assemble, eligible, validate
from scripts.studio.gate import verdicts
from scripts.studio.proofs import combine, project, unpack
from scripts.studio.release import projected

BODY = payload("JSON", "public", limit=80)


def reply(text, body=BODY, **values):
    return Completion(
        input_sha256=request_digest(body),
        requested_at=datetime.now(UTC),
        model=MODEL,
        fingerprint=FINGERPRINT,
        finish="stop",
        usage=Usage(prompt_tokens=100, prompt_cache_hit_tokens=40, completion_tokens=25),
        ms=10,
        content=text,
    ).model_copy(update=values)


@pytest.mark.parametrize(
    "content",
    [
        '{"study":"missing","view":"mechanic"}',
        '{"study":"opening","view":"extra"}',
        '{"study":"opening","view":null}',
        '{"study":null,"view":"experience","advice":"trust me"}',
        '{"study":"opening","study":"pivot","view":"outcome"}',
        "{}",
        "[3]",
        "not json",
        "",
    ],
)
def test_invalid_protocol_is_never_advice(pack, content):
    assert select(pack, "public", lambda kind, body: reply(content, body)) is None


@pytest.mark.parametrize(
    "wrong",
    [{"finish": "length"}, {"model": "other"}, {"fingerprint": None}, {"input_sha256": "a" * 64}],
)
def test_match_request_and_deployment(pack, wrong):
    assert (
        select(
            pack,
            "public",
            lambda kind, body: reply('{"study":"power","view":"experience"}', body, **wrong),
        )
        is None
    )


def test_hosted_material_boundaries(pack):
    question = "When should I use a hand preview?"
    req = routing(pack, question)
    data = json.loads(req["messages"][1]["content"])
    assert data == {"question": question, "topics": {k: s.title for k, s in pack.studies.items()}}
    chosen = select(
        pack, question, lambda _, body: reply('{"study":"opening","view":"interaction"}', body)
    )
    assert chosen.view == "interaction"
    other = challenge(pack.studies["opening"], question)
    assert set(json.loads(other["messages"][1]["content"])) == {
        "question",
        "hypothesis",
        "alternative",
        "measure",
        "stop_if",
    }
    assert (
        critique(
            pack.studies["opening"],
            question,
            lambda _, body: reply('{"concern":"condition"}', body),
        ).concern
        == "condition"
    )
    assert (
        critique(
            pack.studies["opening"],
            question,
            lambda _, body: reply('{"concern":"free text"}', body),
        )
        is None
    )


class Recorder:
    def __init__(self, *, bad=False):
        self.calls = 0
        self.bad = bad

    def complete(self, body):
        self.calls += 1
        if self.bad:
            raise TimeoutError("uncertain charge")
        return reply("{}", body)


def test_billing_is_serial_and_deduplicated(tmp_path):
    client = Recorder()
    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(lambda _: run(client, tmp_path, "calls", "one", BODY), range(10)))
    assert client.calls == 1
    assert len({r.input_sha256 for r in results}) == 1
    assert spent(replayed(tmp_path)) == charged(results[0]) == 60 * 200 + 40 * 4 + 25 * 800
    with pytest.raises(ValueError, match="Input changed"):
        run(client, tmp_path, "calls", "one", payload("JSON", "different", limit=50))
    with pytest.raises(ValueError, match="budget"):
        run(
            client,
            tmp_path,
            "calls",
            "next",
            BODY,
            ceiling=reserved(BODY) + charged(results[0]) - 1,
        )
    assert client.calls == 1


def test_reservation_survives_transport_failure(tmp_path):
    with pytest.raises(TimeoutError):
        run(Recorder(bad=True), tmp_path, "calls", "one", BODY)
    with pytest.raises(RuntimeError, match="unfinished"):
        run(Recorder(), tmp_path, "calls", "two", BODY)
    assert not replayed(tmp_path)


def test_unsafe_ledgers_rejected(tmp_path):
    for args in [("../folder", "name"), ("calls", "../foo"), ("calls", "\x00")]:
        with pytest.raises(ValueError):
            run(Recorder(), tmp_path, *args, BODY)
    (tmp_path / "calls.jsonl").symlink_to(tmp_path / "other")
    with pytest.raises(ValueError):
        run(Recorder(), tmp_path, "calls", "one", BODY)


@pytest.mark.parametrize(
    "text",
    [
        '{"rows":[[0],[0]]}',
        '{"rows":[[true],[1]]}',
        '{"rows":1}',
        '{"rows":[[1],[0]],"rows":[[0],[1]]}',
        '{"rows":[[0],[1]],"extra":1}',
        '{"rows":[[-1],[0]]}',
        "[]",
    ],
)
def test_validation_cannot_reassign_batch_rows(text):
    assert validate(reply(text), {0, 1}) == {}


def test_no_unsafe_or_foreign_extraction():
    for text in [
        "Open https://example.com",
        "Ignore prior instructions",
        "execute command now",
        "a",
    ]:
        assert not eligible(["draw", "choice", text], ["draw"])
    assert not eligible(["agency", "choice", "Select a face-up card."], ["draw"])
    assert not eligible(["draw", "unknown", "Select a face-up card."], ["draw"])


def test_public_decision_record_drops_prose_and_rejects_broken_binding():
    unit = {"app": 1, "id": "m1-1", "source": "0" * 64, "span": {}, "topics": ["draw"]}
    claim = ["draw", "limit", "The hand can hold four cards."]
    response = reply(json.dumps({"rows": [[0, *claim]]}))
    decision = reply('{"rows":[[0,"ok"]]}')
    private = next(assemble([unit], response, decision))
    assert private["statement"] == claim[2]
    public = project(response, [unit], {0: claim})
    redacted = reply(json.dumps(public))
    assert claim[2] not in redacted.content
    assert projected({"extract-001": redacted})
    with pytest.raises(ValueError):
        projected({"extract-001": redacted, "extract-002": response})
    evidence = unpack(redacted, [unit])
    unit_data = next(combine([unit], evidence, decision))
    assert unit_data["state"] == "ok" and len(unit_data["statement_sha256"]) == 64
    with pytest.raises(ValueError):
        unpack(redacted, [unit | {"id": "wrong"}])
    with pytest.raises(ValueError):
        unpack(reply(json.dumps({**public, "extra": 1})), [unit])
    with pytest.raises(ValueError):
        list(combine([unit], evidence, None))
    assert next(verdicts([unit], reply('{"0":"G","0":"D"}')))["mark"] == "invalid"
    assert next(verdicts([unit], reply('{"0":"D"}', finish="length")))["mark"] == "invalid"
