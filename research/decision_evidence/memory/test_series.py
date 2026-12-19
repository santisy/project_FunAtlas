"""Scope, visibility, charging and evidence withdrawal for the private series profile."""

import pytest
from pydantic import ValidationError

from ..common import digest
from ..lab.session import SetBrief
from ..probes.test_probes import BRIEF, observation
from .series import Request, SeriesSession

GOAL = dict(field="won", op="eq", value=True)
SCOPE = dict(build_sha256="1" * 64, reset_sha256="2" * 64, goal=GOAL, reset="opening")
START = dict(priority="fewest", extra_runs=0)


def session():
    s = SeriesSession(None)
    s.set_brief(SetBrief(brief=BRIEF))
    return s


def run(path="aaa", won=False, **changes):
    item = observation(path, won, **changes)
    return {"artifact": digest(item), **item}


def act(s, action="observe", prior=None, **fields):
    params = dict(scope=SCOPE, revision=s.version, action=action)
    if prior:
        params["previous"] = prior.head
    return s.follow(Request.model_validate({**params, **fields}))


def test_recalculate_for_new_loss():
    s = session()
    a = act(s, start=dict(priority="latest", extra_runs=2), run=run())
    assert a.report.next_run.prefix == list("aab")
    b = act(s, prior=a, run=run("aab", True))
    assert b.additional == 1 and b.report.latest.proven
    c = act(s, prior=b, start=START, run=run("abb"))
    assert c.reused_at_start == 2 and c.supplied == 2 and c.distinct == 3
    assert c.report.status == "confirmed" and c.report.extra_used == 0
    assert c.report.fewest.first_change == 2 and c.report.fewest.changes == 1
    assert c.report.latest and not c.report.latest.proven
    assert act(s, "read", question=1).report == b.report
    assert act(s, "read", question=1).head == c.head
    # Caller mutation of a local answer must not alter a stored report.
    c.report.fewest.path.append("z")
    assert act(s, "read").report.fewest.path == list("aab")


def test_original_win_but_subsequent_loss():
    s = session()
    a = act(s, start=START, run=run("aab", True))
    assert a.report.status == "already_won"
    b = act(s, prior=a, start=START, run=run())
    assert b.report.latest.proven and b.report.status == "confirmed"
    assert b.reused_at_start == 1 and b.additional == 0


def test_duplicate_runs_are_charged_once_each():
    s = session()
    a = act(s, start=dict(START, extra_runs=1), run=run())
    b = act(s, prior=a, run=run(artifact="7" * 64))
    assert b.additional == 1 and b.distinct == 1 and b.report.status == "budget_exhausted"
    c = act(s, prior=b, start=START, run=run())
    assert c.reused_at_start == 0 and c.supplied == 2 and c.additional == 1


def test_caps_and_revision():
    s = session()
    prior = None
    for i in range(32):
        prior = act(s, prior=prior, start=START, run=run())
        assert prior.supplied == i + 1
    with pytest.raises(ValueError, match="full"):
        act(s, prior=prior, start=START, run=run())
    previous = s.version
    s.set_brief(SetBrief(brief=BRIEF, previous=previous))
    assert s.version != previous
    with pytest.raises(ValueError, match="revision"):
        act(s, "read", revision=previous)
    with pytest.raises(ValueError, match="Begin"):
        act(s, "read")
    with pytest.raises(ValueError, match="Begin"):
        act(s, prior=prior, start=START, run=run())
    assert act(s, start=START, run=run()).reused_at_start == 0


@pytest.mark.parametrize(
    "patch",
    [
        dict(run=run(artifact=None)),
        dict(run=run(artifact="bad")),
        dict(start=dict(START, extra_runs=64)),
        dict(start=dict(START, extra_runs=True)),
        dict(scope=dict(SCOPE, goal=dict(GOAL, value={"given": "other"}))),
        dict(run=run(file="secret")),
        dict(concern="changed"),
        dict(question=2),
        dict(stage=3),
    ],
)
def test_schema(patch):
    s = session()
    with pytest.raises(ValidationError):
        act(s, **{"start": START, "run": run(), **patch})
    assert s.series is None


@pytest.mark.parametrize(
    "patch",
    [
        dict(build_sha256="5" * 64),
        dict(reset="other"),
        dict(reset_sha256="4" * 64),
        dict(goal=dict(GOAL, value=False)),
    ],
)
def test_no_cross_scope_read_or_write(patch):
    s = session()
    a = act(s, start=START, run=run())
    with pytest.raises(ValueError, match="Scope changed"):
        act(s, prior=a, start=START, run=run(), scope=dict(SCOPE, **patch))
    with pytest.raises(ValueError, match="Scope changed"):
        act(s, "read", scope=dict(SCOPE, **patch))
    assert act(s, "read") == a


@pytest.mark.parametrize(
    "sample,reason",
    [
        (run(won=True), "outcome_changed"),
        (run(terminal={"won": False, "reward": "zero"}), "outcome_changed"),
        (run("aa"), "terminal_changed"),
        (run("aaaa"), "terminal_changed"),
        (run("aac", menus=[["b", "a"], ["a", "b"], ["a", "c"]]), "menu_changed"),
        (run("aab", artifact=run()["artifact"]), "artifact_reused_for_different_path"),
        (run(reset="later"), "reset_changed"),
        (run(terminal={}), "missing won"),
        (run(ended=False), "incomplete_run"),
        (run(deterministic=False), "unverified_controls"),
        (run(control="unknown"), "unverified_controls"),
        (run(complete_menus=False), "unverified_controls"),
    ],
)
def test_invalid_observation_withdraws_earlier_reports(sample, reason):
    s = session()
    a = act(s, start=START, run=run())
    b = act(s, prior=a, start=START, run=sample)
    assert b.state == "withdrawn" and b.reason == reason and not b.report
    assert act(s, "read", question=1) == b
    with pytest.raises(ValueError, match="withdrawn"):
        act(s, prior=b, start=START, run=run())


def test_stale_reads_conflicts_and_isolation():
    a, b = session(), session()
    x = act(a, start=dict(START, extra_runs=2), run=run())
    with pytest.raises(ValueError, match="Begin"):
        act(b, "read")
    with pytest.raises(ValueError, match="head"):
        act(a, previous=x.report.receipt, run=run())
    with pytest.raises(ValueError, match="Finish"):
        act(a, prior=x, start=START, run=run())
    with pytest.raises(ValueError, match="Unknown"):
        act(a, "read", question=2)
    y = act(a, "withdraw", prior=x, concern="suspect")
    assert y.state == "withdrawn" and not y.report and act(a, "read") == y
    assert act(b, start=START, run=run("baa", True)).supplied == 1


def test_fixed_units():
    scope = dict(SCOPE, goal=dict(field="distance", op="ge", value=dict(unit="km", value=22)))
    s = session()
    win = run(terminal=dict(distance=dict(unit="km", value=22)))
    x = act(s, start=START, scope=scope, run=win)
    assert x.report.status == "already_won"
    bad = run("abb", terminal=dict(distance=dict(unit="tiles", value=23)))
    y = act(s, prior=x, scope=scope, start=START, run=bad)
    assert y.state == "withdrawn" and y.reason == "unit mismatch for distance"


def test_incomplete_question_cannot_start_without_setup():
    s = session()
    a = act(s, start=START, run=run())
    with pytest.raises(ValueError, match="Begin"):
        act(s, prior=a, run=run())
    assert act(s, "read") == a
