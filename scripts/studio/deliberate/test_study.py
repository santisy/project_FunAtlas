"""No-network checks of delivery, retry bounds, metering and assignment."""

from collections import Counter
from itertools import permutations

import httpx
import pytest

from funatlas.flash import MODEL, Flash, request_digest
from funatlas.studio import deliberate
from funatlas.studio.billing import FINGERPRINT
from funatlas.studio.engine import encode

from ..first_turn import protocol as first
from ..first_turn import run as old
from ..first_turn.test_study import DATA, PROPOSAL, response
from . import protocol as p
from . import report, run


def test_private_provider_fields_never_enter_the_receipt(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "fixture")

    def transport(request):
        assert request.method == "POST"
        return httpx.Response(
            200,
            json={
                "model": MODEL,
                "system_fingerprint": FINGERPRINT,
                "usage": {"prompt_tokens": 105, "completion_tokens": 250},
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"content": "{}", "reasoning_content": "provider-only fixture"},
                    }
                ],
            },
        )

    with Flash(transport=httpx.MockTransport(transport)) as client:
        reply = client.complete(deliberate.request(encode(DATA)))
    assert reply.content == "{}"
    assert "provider-only" not in reply.model_dump_json()


def test_same_serialized_input_and_one_format_retry():
    invalid = {**PROPOSAL, "references": [{"key": "forged", "connection": "Could it work?"}]}
    prepared = [invalid, PROPOSAL]
    receipts = []

    def generate(stage, body):
        assert body == deliberate.request(encode(DATA), retry=bool(receipts))
        assert body["max_tokens"] == 4096
        assert body["thinking"] == {"type": "enabled"}
        assert body["reasoning_effort"] == "high"
        assert "temperature" not in body
        assert stage == "deliberate"
        return response(body, prepared[len(receipts)])

    draft = deliberate.write(generate, receipts, DATA)
    assert len(receipts) == 2
    assert draft.answer == PROPOSAL["answer"]


def test_no_retry_for_truncation_and_no_reroll_after_second_invalid_output():
    def short(stage, body):
        raise old.Truncated

    assert old.attempt(deliberate.write, short, [], DATA) == (None, "truncated")
    receipts = []

    def malformed(stage, body):
        return response(body, {})

    assert old.attempt(deliberate.write, malformed, receipts, DATA) == (None, "invalid_format")
    assert len(receipts) == 2
    with pytest.raises(ValueError, match="first-turn"):
        deliberate.write(malformed, [], {**DATA, "turn": 2})


def test_registered_labels_and_cap_precede_provider_contact(tmp_path):
    initial = deliberate.request(encode(DATA))
    locked = {"utc": first.now(), "inputs": {"0/offered": {"initial": request_digest(initial)}}}
    tape = run.Tape(tmp_path, locked)
    tape.label = "0/candidate_offered"
    with pytest.raises(ValueError, match="Unregistered"):
        tape("deliberate", {**initial, "max_tokens": 100})
    tape.units = p.CAP
    with pytest.raises(ValueError, match="ceiling"):
        tape("deliberate", initial)
    assert not tape.calls


def test_balanced_allocation_and_evidence_positions():
    jobs = p.order("test")
    fixtures = first.fixtures()
    assert len({j["label"] for j in jobs}) == 24
    assert {tuple(j["answers"].values()) for j in jobs} == set(permutations(p.ARMS))
    assert Counter((fixtures[j["index"]]["genre"], j["conditions"][0]) for j in jobs) == Counter(
        {(g, c): 2 for g in first.GENRES for c in first.CONDITIONS}
    )


def test_offer_does_not_replace_the_primary_writer_contrast():
    cases = {
        "5": {
            arm: {key: arm == "candidate_offered" for key in (*first.AXES, "pass")}
            for arm in p.ARMS
        }
    }
    groups = report.comparison(cases)["paired_indices"]
    assert groups["writer_with_records"]["gain"] == [5]
    assert groups["writer_without_records"]["neither"] == [5]
    assert groups["records_original"]["neither"] == [5]
    assert groups["records_candidate"]["gain"] == [5]


def test_the_candidate_never_reads_the_original_answer_or_case_key(tmp_path):
    jobs = p.order("mock")[:1]
    index = str(jobs[0]["index"])
    records = {
        index: {
            "offered": DATA,
            "empty": {**DATA, "evidence": []},
            "criterion": "Private assessment fixture",
            "request": {"question": "fixture"},
            "answers": {
                "original_empty": {"answer": "First archived draft"},
                "original_offered": {"answer": "Second archived draft"},
            },
        }
    }
    original = {
        index: {arm: {"status": "proposal", "cited": []} for arm in records[index]["answers"]}
    }
    registration = p.registration(records, "mock", first.now())
    assert registration["max_retry_chars"] <= 12000

    class Model:
        def measure(self, stage, body):
            text = body["messages"][1]["content"]
            assert text in [encode(DATA), encode({**DATA, "evidence": []})]
            assert "assessment fixture" not in text and "archived draft" not in text
            return response(body, PROPOSAL)

    tape = run.Tape(tmp_path, registration, Model())
    panels, sealed = run.compare(tape, records, original, jobs, registration)
    assert len(tape.calls) == 2
    presented = panels["cases"][jobs[0]["label"]]["answers"]
    assert sum("archived draft" in row["answer"] for row in presented.values()) == 2
    assert all("references" not in row for row in presented.values())
    assert run.compare(run.Tape(tmp_path, registration), records, original, jobs, registration) == (
        panels,
        sealed,
    )


def test_meter_keeps_cached_calls_separate_from_new_charges():
    def row(label):
        result = response(deliberate.request(encode(DATA)), PROPOSAL)
        return {"label": label, "stage": "deliberate", "reply": result.model_dump(mode="json")}

    earlier = [row("0/planner"), row("0/original_offered"), row("0/checked_offered")]
    current = [row("0/candidate_offered"), row("0/candidate_offered")]
    costs = report.usage(earlier, current)
    assert costs["new_charges"]["attempts"] == 2
    assert costs["new_charges"]["format_retries"] == 1
    assert set(costs["by_stage_including_archive"]) == {
        "planner",
        "original_offered",
        "candidate_offered",
    }
