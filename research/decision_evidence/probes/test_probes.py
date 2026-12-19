"""Abstentions, determinism and the two different definitions of the best recovery."""

import pytest
from pydantic import ValidationError

from ..lab.session import SetBrief
from .profile import Experiment, ProbeSession

BRIEF = dict(
    project="fresh",
    build="first",
    question="Which action could preserve this run?",
    rules=[dict(name="target", text="Reach the goal.")],
)
SETUP = dict(
    reset="opening",
    origin="hypothetical",
    goal=dict(field="won", op="eq", value=True),
    extra_runs=20,
)


def state():
    s = ProbeSession(None)
    s.set_brief(SetBrief(brief=BRIEF))
    return s


def observation(path="aaa", won=False, **override):
    return {
        **dict(
            reset="opening",
            control="player",
            deterministic=True,
            complete_menus=True,
            ended=True,
            path=list(path),
            menus=[["a", "b"] for _ in path],
            terminal={"won": won},
        ),
        **override,
    }


def send(session, run=None, prev=None, **opts):
    args = dict(previous=prev.receipt) if prev else dict(setup=SETUP)
    request = dict(
        case="trial", revision=session.version, priority="latest", run=run or observation()
    )
    return session.probe(Experiment.model_validate({**request, **args, **opts}))


def test_latest_and_fewest_can_conflict():
    # All endings under aa lose. The two possible wins are abb and baa.
    s = state()
    start = send(s)
    assert start.next_run.prefix == list("aab")
    best = send(s, observation("baa", True), start)
    assert best.fewest.proven and best.fewest.changes == 1
    assert not best.latest.proven and best.latest.first_change == 1
    assert best.bound.change_by == 3 and best.bound.at_least_edits == 1
    later = send(s, observation("abb", True), best)
    assert later.latest.path == list("abb") and not later.latest.proven
    proof = send(s, observation("aab"), later)
    assert proof.status == "confirmed"
    assert proof.latest.path == list("abb") and proof.latest.proven
    assert proof.fewest.path == list("baa") and proof.fewest.proven
    assert proof.bound.failed_endings == 2 and proof.bound.failed_prefix == ["a", "a"]
    assert proof.open_edges > 0 and proof.next_run is None


def test_unobserved_sibling_keeps_latest_unknown():
    s = state()
    start = send(s, setup=dict(SETUP, extra_runs=1))
    best = send(s, observation("baa", True), start)
    assert best.status == "budget_exhausted" and not best.next_run
    assert best.latest and not best.latest.proven and best.fewest.proven
    with pytest.raises(ValueError, match="closed"):
        send(s, observation("aab"), best)


def test_no_win_requires_the_last_branch():
    s = state()
    x = send(s, observation("a"))
    assert x.status == "next" and x.distinct_endings == 1 and x.open_edges == 1
    y = send(s, observation("b"), x)
    assert y.status == "no_win" and y.open_edges == 0 and y.bound is None
    assert y.latest is None and y.fewest is None


def test_start_win_and_zero_budget():
    s = state()
    assert send(s, observation("a", True)).status == "already_won"
    out = send(s, case="alt", setup=dict(SETUP, extra_runs=0))
    assert out.status == "budget_exhausted" and not out.latest and out.bound.change_by == 3


@pytest.mark.parametrize(
    ("data", "status"),
    [
        (dict(deterministic=False), "unconfirmed"),
        (dict(complete_menus=False), "unconfirmed"),
        (dict(control="unknown"), "unconfirmed"),
        (dict(control="chance_or_opponent"), "unconfirmed"),
        (dict(ended=False), "incomplete"),
        (dict(terminal={}), "incomplete"),
        (dict(terminal={"won": "false"}), "incomplete"),
        (dict(reset="other"), "inconsistent"),
    ],
)
def test_unreliable_report_stops_experiment(data, status):
    s = state()
    first = send(s)
    result = send(s, observation(**data), first)
    assert result.status == status
    assert not result.bound and not result.next_run and not result.latest and not result.fewest
    with pytest.raises(ValueError, match="closed"):
        send(s, observation("aab"), result)


@pytest.mark.parametrize(
    ("sample", "reason", "prefix"),
    [
        (observation(won=True), "outcome_changed", "aaa"),
        (observation(terminal=dict(won=False, cost="unexpected")), "outcome_changed", "aaa"),
        (observation("aa"), "terminal_changed", "aa"),
        (observation("aaaa"), "terminal_changed", "aaa"),
        (observation("ac", menus=[["a", "b"], ["a", "c"]]), "menu_changed", "a"),
    ],
)
def test_dirty_reset_revokes_witness(sample, reason, prefix):
    s = state()
    first = send(s)
    prior = send(s, observation("aab", True), first)
    assert prior.latest.proven
    result = send(s, sample, prior)
    assert result.status == "inconsistent" and not result.latest and not result.fewest
    assert result.reason == reason and result.issue_at == list(prefix)


def test_nonuniform_and_unmatched_trailing_actions():
    s = state()
    x = send(s, observation("aaaa"), priority="fewest")
    y = send(s, observation("b", True), x, priority="fewest")
    assert y.fewest.changes == 4 and y.fewest.first_change == 1
    z = send(s, observation("abaa", True), y, priority="fewest")
    assert z.status == "confirmed" and z.fewest.changes == 1
    alt = send(s, observation("a"), case="another")
    last = send(s, observation("bxx", True, menus=[["a", "b"], ["x"], ["x"]]), alt, case="another")
    assert last.latest.proven and last.fewest.proven and last.fewest.changes == 3


def test_reordered_menu_repeat_and_stale_receipt():
    s = state()
    first = send(s)
    second = send(s, observation(menus=[["b", "a"]] * 3), first)
    assert (
        second.distinct_endings == 1
        and second.next_run == first.next_run
        and second.extra_used == 1
    )
    with pytest.raises(ValueError, match="latest replay"):
        send(s, observation("aab", True), first)
    final = send(s, observation("aab", True), second)
    assert final.extra_used == 2 and final.latest.proven


def test_new_revision_and_unknown_case():
    s = state()
    rev = s.version
    first = send(s)
    other = state()
    with pytest.raises(ValueError, match="Unknown replay"):
        send(other, observation("aab"), first)
    s.set_brief(SetBrief(brief=dict(BRIEF, build="other"), previous=rev))
    with pytest.raises(ValueError, match="brief revision"):
        send(s, observation("aab"), first, revision=rev)
    with pytest.raises(ValueError, match="Unknown replay"):
        send(s, observation("aab"), first)
    assert send(s).extra_used == 0


def test_artifact_binding_and_case_capacity():
    s = state()
    opt = dict(SETUP, origin="replay_reference")
    with pytest.raises(ValueError, match="artifact"):
        send(s, setup=opt)
    first = send(s, observation(artifact="a" * 64), setup=opt)
    with pytest.raises(ValueError, match="artifact"):
        send(s, observation("aab"), first)
    assert send(s, observation("aab", True, artifact="b" * 64), first).extra_used == 1
    for i in range(3):
        send(s, case="demo-" + str(i))
    with pytest.raises(ValueError, match="limit"):
        send(s, case="excess")


@pytest.mark.parametrize(
    "sample",
    [
        observation(menus=[]),
        observation("a", menus=[["b"]]),
        observation("a", menus=[["a", "a"]]),
        observation("a", menus=[["a"]] * 2),
        observation("a" * 25),
        observation(ended=1),
        observation(script="no"),
        observation(terminal=dict(won=1)),
    ],
)
def test_bad_input(sample):
    with pytest.raises(ValidationError):
        send(state(), sample)


def test_units_must_match_goal():
    s = state()
    setup = dict(SETUP, goal=dict(field="distance", op="ge", value=dict(value=10, unit="km")))
    trial = observation(terminal=dict(distance=dict(value=9, unit="m")))
    assert send(s, trial, setup=setup).status == "incomplete"
