import pytest

from research.maker_workflows.effects.cold import alternate
from research.maker_workflows.effects.known import compare
from research.maker_workflows.effects.supply import position


@pytest.mark.parametrize(
    ("base", "role", "n", "expected"),
    [
        (["a", "b", "c"], ["a", "x", "b", "y"], 3, ["a", "x", "b"]),
        (["a", "b"], ["a", "b"], 2, ["a", "b"]),
        (["a", "b"], [], 2, ["a", "b"]),
        ([], ["a"], 0, []),
        (["a", "a"], ["a", "a"], 2, ["a"]),
    ],
)
def test_interleaving_skips_duplicates_and_respects_capacity(base, role, n, expected):
    assert alternate(base, role, n) == expected
    assert position(expected, "absent") is None
    if expected:
        assert position(expected, expected[0]) == 1


def small_trial(proposal, characters=56):
    q = "task"
    question = dict(
        lists={edition: {"checked": ["a"]} for edition in ("v04", "v05")},
        records={"a": dict(key="a", first="direct", second="direct")},
    )
    history = {arm: {"offered": ["a"]} for arm in ("standard", "fixed")}
    traces = {"records": [dict(key="a", released=True)]}
    baseline = dict(keys=["a"], characters=50)
    test = dict(keys=proposal, characters=characters)
    methods = dict(current=baseline, interleaved=test, roles=baseline)
    return compare(
        {q: question}, {q: {"checked": ["a"]}}, {q: traces}, {q: history}, {}, {q: methods}
    )


def test_replacing_evidence_with_an_ungraded_pair_reports_both_outcomes():
    result = small_trial(["b"])
    assert result["counts"]["interleaved"]["ungraded"] == 1
    assert result["counts"]["interleaved"]["lost"] == 1
    assert result["counts"]["interleaved"]["seen"] == 0
    assert result["counts"]["current"]["seen"] == 1
    assert result["cases"]["task"]["current"]["matching"] == [1]


@pytest.mark.parametrize(("proposal", "size"), [(["a", "b"], 82), (["a"], 11501), (["a", "a"], 72)])
def test_wider_inputs_cannot_be_counted_as_an_improvement(proposal, size):
    with pytest.raises(ValueError, match="budget"):
        small_trial(proposal, size)
