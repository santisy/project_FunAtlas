"""Offline contract checks for the isolated first-turn comparison."""

import json
from collections import Counter
from datetime import UTC, datetime
from itertools import permutations

import pytest

from funatlas.flash import MODEL, Completion, Usage, payload, request_digest
from funatlas.studio import first_turn
from funatlas.studio.billing import FINGERPRINT
from funatlas.studio.design_dialogue import Decision

from . import protocol as p
from . import report
from .run import Tape, answers

DATA = {
    "turn": 1,
    "game": "Pick which pipe to open.",
    "prior": [],
    "ask": "Which should I try?",
    "playtest": "Left is more common.",
    "previous_suggestion": "",
    "intent": "design",
    "scope": {},
    "evidence": [{"key": "mine", "statement": "A source unrelated to the draft."}],
}
PROPOSAL = {
    "status": "proposal",
    "answer": "Try the right pipe first.",
    "mechanism": {
        "rule": "flow",
        "behavior": "turn",
        "experience": "relief",
        "alternative": "pressure",
    },
    "contrast": {
        "assumption": "open",
        "hold_fixed": "time",
        "prediction": "more",
        "rival_prediction": "same",
    },
    "experiment": {"change": "switch", "observe": "turns per pipe", "reconsider": "no variation"},
    "references": [],
}
PASS = {"legal": True, "single": True, "decision": True, "metric": True, "issue": None}
FAIL = {**PASS, "metric": False, "issue": "The rate is fixed."}


def response(body, item):
    return Completion(
        model=MODEL,
        input_sha256=request_digest(body),
        fingerprint=FINGERPRINT,
        requested_at=datetime.now(UTC),
        ms=12,
        finish="stop",
        content=json.dumps(item),
        usage=Usage(prompt_tokens=95, completion_tokens=77),
    )


@pytest.mark.parametrize(
    ("results", "expected"),
    [
        ([PASS], "kept"),
        ([FAIL, PROPOSAL, PASS], "repaired"),
        ([FAIL, PROPOSAL, FAIL], "withdrawn"),
        ([FAIL, {}], "invalid_repair"),
        ([{**FAIL, "metric": "false"}], "invalid_review"),
        ([{**PASS, "issue": "unexpected"}], "invalid_review"),
        (
            [FAIL, {**PROPOSAL, "references": [{"key": "forged", "connection": "Can it work?"}]}],
            "invalid_repair",
        ),
    ],
)
def test_bounded_candidate(results, expected):
    calls = []

    def send(stage, body):
        data = json.loads(body["messages"][1]["content"])
        if stage == "first-audit":
            assert set(data) == {"maker", "draft"}
            assert "references" not in data["draft"]
            assert "evidence" not in data["maker"]
        else:
            assert stage == "first-repair"
            assert data == {**DATA, "defect": FAIL["issue"]}
        calls.append(stage)
        return response(body, results[len(calls) - 1])

    outcome = first_turn.assess(send, DATA, Decision.model_validate(PROPOSAL))
    assert outcome.status == expected
    assert bool(outcome.proposal) == (expected in {"kept", "repaired"})
    assert len(calls) == len(results)


def test_first_turn_only():
    with pytest.raises(ValueError, match="first-turn"):
        first_turn.assess(None, {**DATA, "turn": 2}, Decision.model_validate(PROPOSAL))


def test_balanced_assignment_and_no_hidden_inputs():
    jobs = p.order("seed")
    fixtures = p.fixtures()
    assert len({j["label"] for j in jobs}) == 24
    assert {tuple(j["answers"].values()) for j in jobs} == set(permutations(p.ARMS))
    assert Counter((fixtures[j["index"]]["genre"], j["conditions"][0]) for j in jobs) == Counter(
        {(g, c): 2 for g in p.GENRES for c in p.CONDITIONS}
    )
    for case in fixtures:
        assert case["criterion"] not in p.request(case).model_dump_json()


def test_one_shared_draft_per_condition_and_anonymous_panels(tmp_path):
    class Model:
        def measure(self, stage, body):
            return response(body, PASS if stage == "first-audit" else PROPOSAL)

    locked = {"utc": p.now()}
    tape = Tape(tmp_path, locked, Model())
    jobs = p.order("seed")[:1]
    contexts = {str(jobs[0]["index"]): DATA}
    result, panels = answers(tape, jobs, contexts)
    assert [row["stage"] for row in tape.calls] == [
        "answer",
        "answer",
        "first-audit",
        "first-audit",
    ]
    assert tape.calls[0]["reply"]["input_sha256"] != tape.calls[1]["reply"]["input_sha256"]
    assert not any(arm in json.dumps(panels) for arm in p.ARMS)
    assert "references" not in json.dumps(panels)
    assert answers(Tape(tmp_path, locked), jobs, contexts) == (result, panels)
    with pytest.raises(ValueError, match="receipt"):
        answers(Tape(tmp_path, locked), jobs, {str(jobs[0]["index"]): {**DATA, "ask": "Changed"}})


def test_budget_and_ambiguous_billing_stop_before_a_new_request(tmp_path):
    tape = Tape(tmp_path, {"utc": p.now()})
    tape.units = p.CAP
    with pytest.raises(ValueError, match="ceiling"):
        tape("answer", payload("system", "user", limit=42))
    tape.pending.touch()
    with pytest.raises(ValueError, match="Unsettled"):
        Tape(tmp_path, {"utc": p.now()})


def test_identical_and_missing_answers_cannot_receive_inconsistent_scores():
    jobs = p.order("seed")[:1]
    label = jobs[0]["label"]
    panels = {"cases": {label: {"answers": {"A": {}, "B": {}, "C": None, "D": None}}}}
    marks = {key: {"passes": [key in "AB"] * 4, "note": "One short check."} for key in "ABCD"}
    review = {"panels_sha256": p.digest(panels), "cases": {label: marks}}
    assert report.ratings(review, panels, jobs)
    marks["B"]["passes"][2] = False
    with pytest.raises(ValueError, match="duplicate"):
        report.ratings(review, panels, jobs)
    marks["B"]["passes"][2] = True
    marks["C"]["passes"][2] = True
    with pytest.raises(ValueError, match="Invalid rating"):
        report.ratings(review, panels, jobs)


def test_an_unavailable_plan_counts_as_four_unavailable_opportunities(tmp_path):
    jobs = p.order("test")
    tape = Tape(tmp_path, {"utc": p.now()})
    states, panels = answers(tape, jobs, {})
    assert all(state["original_offered"]["status"] == "no_plan" for state in states.values())
    assert not tape.calls
    assert all(
        answer is None for panel in panels["cases"].values() for answer in panel["answers"].values()
    )
    marks = {
        label: {key: {"passes": [False] * 4, "note": "Missing."} for key in "ABCD"}
        for label in panels["cases"]
    }
    for rater in ("a", "b"):
        p.write(
            tmp_path / f"review-{rater}.json", {"panels_sha256": p.digest(panels), "cases": marks}
        )
    contexts = {"rows": {i: {"failure": "invalid_format"} for i in states}}
    result = report.summarize(tmp_path, jobs, contexts, {"states": states}, panels, [])
    assert result["plans"] == result["contexts_with_records"] == 0
    assert result["agreement"]["same"]["pass"] == 96
    assert result["primary"]["paired_indices"]["check_with_evidence"]["neither"] == list(range(24))


def test_primary_endpoint_requires_every_axis_and_counts_paired_reversals():
    jobs = p.order("test")
    panels = {"cases": {}}
    marks = {}
    for job in jobs:
        label = job["label"]
        i = job["index"]
        panels["cases"][label] = {"answers": {k: {"value": k} for k in "ABCD"}}
        marks[label] = {
            k: {
                "passes": [
                    True,
                    True,
                    True,
                    arm == "checked_offered" if i < 10 else arm == "original_offered",
                ],
                "note": "Metric tested.",
            }
            for k, arm in job["answers"].items()
        }
    scores = report.ratings({"panels_sha256": p.digest(panels), "cases": marks}, panels, jobs)
    summary = report.comparison(scores)
    assert summary["outcomes"]["original_offered"]["legal"] == 24
    assert summary["outcomes"]["original_offered"]["pass"] == 14
    assert summary["outcomes"]["checked_offered"]["pass"] == 10
    assert summary["paired_indices"]["check_with_evidence"]["gain"] == list(range(10))
    assert summary["paired_indices"]["check_with_evidence"]["loss"] == list(range(10, 24))
