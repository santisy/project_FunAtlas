"""No-network validation of sealed inputs, independent randomization and terminal failures."""

from collections import Counter
from itertools import pairwise, permutations

import pytest

from funatlas.studio.engine import encode

from ..first_turn import protocol as first
from ..first_turn.test_study import DATA, PROPOSAL, response
from . import protocol as p
from . import run

CASE = {
    "id": "unshared-id",
    "genre": "puzzle",
    "brief": "Two pipes drain into one reservoir.",
    "question": "Which pipe should open first?",
    "observation": "Players use the left pipe first.",
    "criterion": "Unshared test instructions.",
}


def test_exact_question_without_the_assessment_or_template():
    req = p.request(CASE)
    assert req.question == CASE["question"]
    data, _ = run.dialog.planner_input(req, [])
    assert CASE["criterion"] not in encode(data)
    assert CASE["id"] not in encode(data)


def test_four_arm_positions_and_adjacent_order_are_balanced():
    jobs = p.order("one random seed")
    assert len({j["label"] for j in jobs}) == 12
    for rows in (
        [tuple(j["generation"]) for j in jobs],
        [tuple(j["answers"].values()) for j in jobs],
    ):
        assert len(set(rows)) == 12
        for col in zip(*rows, strict=True):
            assert Counter(col) == Counter({arm: 3 for arm in p.ARMS})
        assert Counter(pair for row in rows for pair in pairwise(row)) == Counter(
            {pair: 3 for pair in permutations(p.ARMS, 2)}
        )


def test_control_differs_only_in_the_evidence_list():
    for source in first.CONDITIONS:
        assert encode(p.window(DATA, "original_" + source)) == encode(
            p.window(DATA, "candidate_" + source)
        )
    assert p.window(DATA, "candidate_empty") == {**DATA, "evidence": []}
    assert p.window(DATA, "original_offered") == DATA
    assert len({key for row in p.writer_hashes(DATA).values() for key in row}) == 8


def test_one_truncation_leaves_the_other_three_opportunities_intact(tmp_path):
    job = next(row for row in p.order("shuffle") if row["index"] == 0)
    hashes = {"0": {"requests": p.writer_hashes(DATA)}}

    class Model:
        def measure(self, stage, body):
            assert CASE["criterion"] not in encode(body)
            assert CASE["id"] not in encode(body)
            answer = response(body, PROPOSAL)
            if stage == "deliberate" and body["messages"][1]["content"] == encode(DATA):
                return answer.model_copy(update={"finish": "length", "content": ""})
            return answer

    locked = {"utc": first.now()}
    tape = run.Tape(tmp_path, locked, Model())
    tape.inputs = hashes
    panels, sealed = run.compare(tape, [CASE], [job], hashes, {"0": DATA})
    assert len(tape.calls) == 4
    assert sealed["states"]["0"]["candidate_offered"]["status"] == "truncated"
    assert sum(answer is None for answer in panels["cases"][job["label"]]["answers"].values()) == 1
    replay = run.Tape(tmp_path, locked)
    replay.inputs = hashes
    assert run.compare(replay, [CASE], [job], hashes, {"0": DATA}) == (panels, sealed)


def test_changed_writer_input_stops_before_a_request(tmp_path):
    tape = run.Tape(tmp_path, {"utc": first.now()})
    tape.inputs = {"0": {"requests": p.writer_hashes(DATA)}}
    tape.label = "0/candidate_empty"
    with pytest.raises(ValueError, match="Changed writer input"):
        run.deliberate.write(tape, [], DATA)
    assert not tape.calls


def test_no_plan_leaves_all_outcomes_in_the_denominator(tmp_path):
    tape = run.Tape(tmp_path, {"utc": first.now()})
    jobs = p.order("shuffle")
    panels, sealed = run.compare(tape, [CASE] * 12, jobs, {}, {})
    assert not tape.calls
    assert len(panels["cases"]) == 12
    assert (
        sum(v["status"] == "no_plan" for row in sealed["states"].values() for v in row.values())
        == 48
    )
