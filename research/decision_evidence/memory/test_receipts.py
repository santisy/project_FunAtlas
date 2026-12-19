"""Ensure that optimistic claims cannot be recovered from malformed study records."""

import json
from pathlib import Path

import pytest

from ..probes.assay import cases, ground
from ..replay import load
from ..timing.oracle import Turn
from .stream import Answer, block, checked_rows, inspect, order
from .verify import checks, exchange, games


def tiny():
    board = {(): Turn(0, ("a", "b"), None)}
    for letter in "ab":
        board[(letter,)] = Turn(0, ("a", "b"), None)
        for end in "ab":
            board[(letter, end)] = Turn(0, (), letter + end == "ab")
    leaves, play = cases(board)
    truth = {p: ground(p, {("a", "b")}, leaves) for p, v in leaves.items() if not v.won}
    return leaves, play, truth


def test_unseen_win_cannot_certify_a_claim():
    leaves, _, truth = tiny()
    path = ("a", "a")
    with pytest.raises(ValueError, match="Witness counter"):
        inspect(leaves[path], {}, Answer(("a", "b"), True, 0, []), leaves, truth[path], "latest")
    with pytest.raises(ValueError, match="early"):
        inspect(leaves[path], {}, Answer(None, False, None, []), leaves, truth[path], "latest")


def test_sequential_replay_keeps_every_route_and_avoids_future_information():
    leaves, play, truth = tiny()
    paths = order(leaves, 1702)
    data = block(paths, leaves, play, truth, "fewest")
    assert len(list(checked_rows([data], leaves, 1702))) == 3
    row = data["rows"][0]
    row[3][1] = 0
    with pytest.raises(ValueError):
        list(checked_rows([data], leaves, 1702))
    row[3][1] = 1
    data["rows"].append(row)
    with pytest.raises(ValueError):
        list(checked_rows([data], leaves, 1702))


def test_reconcile_rejects_unaccounted_costs():
    data = load("repeat-questions")
    record = load("series-check")
    record["streams"]["1702-latest"]["additional"] -= 1
    with pytest.raises(ValueError, match="Inconsistent handler receipts"):
        checks(data, record, load("series-guards"))


@pytest.mark.parametrize("damage", ["end", "head", "count", "report", "withdraw"])
def test_browser_chain_detects_changed_response(damage):
    row = load("series-browser")["runs"][-1]
    first = row["calls"][1]
    if damage == "end":
        first["arguments"]["request"]["run"]["terminal"]["won"] = True
    elif damage == "head":
        first["result"]["head"] = "2" * 64
    elif damage == "count":
        first["result"]["reused_at_start"] = 9
    elif damage == "report":
        first["result"]["report"]["bound"]["change_by"] = 1
    else:
        row["calls"][-1]["result"]["report"] = first["result"]["report"]
    with pytest.raises(ValueError):
        exchange(row, games()["spoon"], "spoon", "retained")


def test_readme_example_executes():
    from ..lab.session import SetBrief
    from ..probes.profile import Experiment, ProbeSession
    from ..probes.test_probes import BRIEF

    f = Path(__file__).parents[1] / "probes" / "README.md"
    sample = json.loads(f.read_text().split("```json\n", 1)[1].split("\n```", 1)[0])
    session = ProbeSession(None)
    v = session.set_brief(SetBrief(brief=BRIEF)).revision
    sample["revision"] = v
    start = session.probe(Experiment.model_validate(sample))
    assert start.next_run.prefix == ["a", "a"]
    del sample["setup"]
    sample["previous"] = start.receipt
    sample["run"].update(path=["a", "a"], terminal={"won": True})
    final = session.probe(Experiment.model_validate(sample))
    assert final.status == "confirmed" and final.latest.proven and final.fewest.proven
