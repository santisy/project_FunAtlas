"""Small offline contracts for the two frozen writer comparisons."""

import json

import pytest

from funatlas.flash import MODEL, Completion, Usage, payload, request_digest
from funatlas.studio import design_dialogue as dialog
from funatlas.studio import followups, source_limits
from funatlas.studio.billing import FINGERPRINT, SCALE, charged, reserved
from funatlas.studio.engine import RETRY, RETRY_RECORD, encode
from scripts.studio import followup_check as choices
from scripts.studio import reference_limits as limits
from scripts.studio.recorded_calls import Tape
from scripts.studio.reference_release import writer_charges
from scripts.studio.v4_dialogue_live import usage

SOURCE = dict(key="draw", statement="One player ran out of cards.", version="Early access")
FACT = dict(turn=1, intent="source", ask="What happened to the hand?", evidence=[SOURCE])
CITATION = dict(key="draw", excerpt="Invented text.", connection="How many cards are available?")
ANSWER = dict(status="explanation", answer=SOURCE["statement"], references=[CITATION])
DRAFT = dict(status="explanation", answer="Spend three coins.", revision="Keep the early purchase.")
REJECT = dict(
    bound="Only two coins are available.", verdict="reject", problem="The price exceeds the budget."
)
ALLOW = dict(bound=REJECT["bound"], verdict="allow")


def completion(body, answer):
    return Completion(
        input_sha256=request_digest(body),
        model=MODEL,
        fingerprint=FINGERPRINT,
        requested_at="2026-12-15T00:00:00Z",
        ms=1,
        finish="stop",
        usage=Usage(prompt_tokens=30, prompt_cache_hit_tokens=10, completion_tokens=15),
        content=encode(answer),
    )


def recorded(answer=ANSWER, *, retry=False):
    instruction = source_limits.LIMITS
    if retry:
        instruction += RETRY + RETRY_RECORD + source_limits.SOURCE_REPAIR
    body = payload(instruction, encode(FACT), limit=1700, output="json_object")
    return body, dict(stage="answer", call=completion(body, answer).model_dump(mode="json"))


def test_bound_source_retry_uses_the_same_window_and_owns_its_citation():
    _, bad = recorded(dict(ANSWER, answer="The player lost 50% of the cards."))
    _, good = recorded(retry=True)
    run = Tape("fact")
    result, receipts = run.exercise(source_limits.limited_fact, FACT, [bad, good])
    assert result.references[0].excerpt == SOURCE["statement"]
    assert [r.input_sha256 for r in receipts] == [s["call"]["input_sha256"] for s in (bad, good)]
    _, unknown = recorded(dict(ANSWER, references=[dict(CITATION, key="unseen")]), retry=True)
    result, bills = run.exercise(source_limits.limited_fact, FACT, [bad, unknown])
    assert result is None and len(bills) == 2


@pytest.mark.parametrize(
    "fault",
    ["digest", "model", "stage", "fingerprint", "empty", "overcharge", "extra", "missing"],
    ids=lambda fault: f"record-{fault}",
)
def test_tape_rejects_unbound_or_unaccounted_samples(fault):
    _, record = recorded()
    samples = [record]
    call = record["call"]
    if fault == "digest":
        call["input_sha256"] = "f" * 64
    elif fault in ("fingerprint", "model"):
        call[fault] = "different"
    elif fault == "stage":
        record["stage"] = "feasibility"
    elif fault in ("empty", "overcharge"):
        call["usage"]["completion_tokens"] = 0 if fault == "empty" else 1_000_000
    elif fault == "extra":
        samples.append(record)
    else:
        samples.clear()
    with pytest.raises(
        ValueError, match=r"Unbound writer call|missing writer calls|Missing writer completion"
    ):
        Tape("fact").exercise(source_limits.limited_fact, FACT, samples)


def test_incomplete_reply_is_withheld_and_still_consumes_the_shared_budget():
    body, sample = recorded()
    sample["call"]["finish"] = "length"
    tape = Tape("fact", limit=reserved(body))
    result, _ = tape.exercise(source_limits.limited_fact, FACT, [sample])
    assert result is None and tape.spent == charged(Completion.model_validate(sample["call"])) > 0
    costs = usage(list(writer_charges([sample])))
    assert costs["requests"] == 1 and costs["estimated_peak_cny"] == tape.spent / SCALE
    with pytest.raises(ValueError, match="study limit"):
        tape.exercise(source_limits.limited_fact, FACT, [sample])


def test_truncated_retry_and_first_attempt_each_count_once():
    _, first = recorded(dict(ANSWER, answer="The player lost 50% of the cards."))
    _, retry = recorded(retry=True)
    retry["call"]["finish"] = "length"
    samples = [first, retry]
    tape = Tape("fact")
    result, receipts = tape.exercise(source_limits.limited_fact, FACT, samples)
    assert result is None and len(receipts) == 1
    costs = usage(list(writer_charges(samples)))
    assert costs["requests"] == 2 and costs["estimated_peak_cny"] == tape.spent / SCALE


@pytest.fixture
def correction_context():
    return choices.context(
        dict(brief="Two coins.", previous="Buy at entry.", followup="Can I afford it?")
    )


def test_candidate_repair_and_format_retries_fit_a_full_evidence_window(correction_context):
    suffix = RETRY + RETRY_RECORD
    allowance = 12_000 - len(dialog.WRITE + suffix + dialog.WRITE_REPAIR)
    assert allowance + len(source_limits.LIMITS + suffix + source_limits.SOURCE_REPAIR) <= 12_000
    data = correction_context
    data["evidence"] = [dict(SOURCE, project_notes=[dict(id="local", text="Private observation.")])]
    data["game"] += "x" * (allowance - len(encode(data)))
    rejected = dict(DRAFT, answer=SOURCE["statement"] + " Private observation. Spend three coins.")
    correction = dict(REJECT, bound='"' * 180, problem="\\" * 180)
    replies = iter([{}, rejected, correction, {}, dict(DRAFT, answer="Spend two coins."), ALLOW])
    calls = []

    def replay(stage, body):
        calls.append((stage, body))
        return completion(body, next(replies))

    bills = []
    answer = followups.write(replay, bills, data)
    assert answer.answer == "Spend two coins." and "rejected_condition" not in data
    assert [stage for stage, _ in calls] == ["answer", "answer", "feasibility"] * 2
    assert bills[2].discarded.problem == "'" * 180 + " " + "/" * 180
    assert bills[2].discarded.draft.answer == "[…] […] Spend three coins."
    for i, (stage, body) in enumerate(calls):
        system, user = [m["content"] for m in body["messages"]]
        assert len(system + user) <= 12_000
        if stage == "answer":
            assert system.startswith(followups.REWRITE if i >= 3 else followups.FOLLOWUP)
            assert body["max_tokens"] == 1700
            assert json.loads(user) == (
                dict(data, rejected_condition=bills[2].discarded.problem) if i >= 3 else data
            )
        else:
            assert body["max_tokens"] == 160 and system == dialog.CHECK
            assert "Private observation" not in user and SOURCE["statement"] not in user


@pytest.mark.parametrize("tail", [[{}, {}], [REJECT, DRAFT, REJECT]])
def test_repeated_invalid_check_or_rejected_rewrite_never_returns_the_draft(
    tail, correction_context
):
    replies = iter([DRAFT, *tail])
    bills = []
    decision = followups.write(
        lambda stage, body: completion(body, next(replies)), bills, correction_context
    )
    assert decision == dialog.abstention() and bills[-1].discarded
    assert bills[-1].discarded.draft.answer == DRAFT["answer"]


def test_checker_outage_does_not_count_as_a_design_rejection(correction_context):
    def fail_check(stage, body):
        if stage == "feasibility":
            raise RuntimeError("Checker unavailable")
        return completion(body, DRAFT)

    bills = []
    with pytest.raises(RuntimeError, match="Checker unavailable"):
        followups.write(fail_check, bills, correction_context)
    assert len(bills) == 1 and not bills[0].discarded


def test_synthetic_followups_keep_the_review_key_out_of_the_writer_input(monkeypatch):
    monkeypatch.setattr(choices, "maker", lambda _: ())
    tasks = list(choices.tasks(None))
    assert [group for _, group, _, _ in tasks] == ["fixed"] * 12 + ["editable"] * 8
    for _, _, data, check in tasks:
        assert data["turn"] == 2 and not data["evidence"]
        assert check not in encode(data) and "check" not in data


def test_protocol_and_case_order_are_bound_before_replay(monkeypatch):
    header = json.loads(choices.LOG.read_bytes().splitlines()[0])
    assert header["protocol"] == choices.binding()
    assert json.loads(limits.SCORE.read_bytes())["protocol"] == limits.binding()
    with pytest.raises(ValueError, match="Changed follow-up protocol"):
        choices.blind(None, dict(header, protocol={}), [])
    assert choices.order(0) == choices.order(1)[::-1] == ["fixed", "choice"]
    monkeypatch.setattr(
        choices, "tasks", lambda _: [("one", "editable", {}, "Do not send this answer key.")]
    )
    with pytest.raises(ValueError, match="Wrong writer case"):
        choices.blind(None, header, [dict(key="one", arm="choice", calls=[])])
    monkeypatch.setattr(limits, "questions", lambda _: [])
    monkeypatch.setattr(limits, "cases", lambda _: [(dict(id="first"), {})])
    with pytest.raises(ValueError, match="Changed writer case"):
        limits.compare(None, [dict(id="second", calls=[])])


def test_editable_gains_require_fixed_feasibility_and_withheld_answers_score_zero():
    positions = {}
    marks = []
    for group in ("fixed", "editable", "maker"):
        for side, arm in zip(("left", "right"), ("fixed", "choice"), strict=True):
            valid = (group, arm) != ("editable", "fixed")
            positions[group, side] = (group, arm, valid)
            mark = "1" if valid else "0"
            marks.append(
                dict(
                    id=group,
                    side=side,
                    feasible=mark,
                    addresses=mark,
                    test=mark,
                    reason="Checked the allowed budget.",
                )
            )
    result = choices.score(positions, marks)
    assert result["eligible"] and result["results"]["editable"]["fixed"]["n"] == 1
    marks[1]["feasible"] = "0"
    assert not choices.score(positions, marks)["eligible"]
    marks[1]["feasible"] = "1"
    marks[3]["test"] = "0"
    assert not choices.score(positions, marks)["eligible"]
    marks[2]["addresses"] = "1"
    with pytest.raises(ValueError, match="withheld answer rated"):
        choices.score(positions, marks)


def test_fact_admission_requires_all_thresholds_on_the_same_run(monkeypatch):
    counts = dict(original=32, limited=32, original_explanation=31, limited_explanation=31)
    result = dict(failed=0, counts=counts)
    review = dict(overclaim=0, addresses_gap=18, narrow_supported=16)
    monkeypatch.setattr(limits, "lines", lambda _: [])
    monkeypatch.setattr(limits, "compare", lambda pack, rows: (result, []))
    monkeypatch.setattr(limits, "judgments", lambda panels, path: review)
    assert limits.evaluate(None)["eligible"]
    for data, key, value in [
        (counts, "limited", 31),
        (counts, "limited_explanation", 30),
        (result, "failed", 1),
        (review, "overclaim", 1),
        (review, "addresses_gap", 17),
        (review, "narrow_supported", 15),
    ]:
        with monkeypatch.context() as m:
            m.setitem(data, key, value)
            assert not limits.evaluate(None)["eligible"], key
