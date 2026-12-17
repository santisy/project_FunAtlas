import pytest

from research.maker_workflows.readiness.rules import ARMS, rules, summarize


def options():
    return {arm: {"valid": True, "keys": list("12345678"), "ready": "2"} for arm in ARMS}


def test_order_does_not_substitute_for_other_selection():
    data = options()
    data["M96"]["keys"] = list("21345678")
    assert rules(data)["M96 agreement"]
    data["C96"]["keys"] = list("73154682")
    assert rules(data)["M96 overlap"] and not rules(data)["M96 agreement"]
    data["C96"]["ready"] = "1"
    assert not rules(data)["M96 overlap"] and rules(data)["M96 ready"]
    data["M24"] = dict(ready="2", valid=False, keys=[])
    assert not rules(data)["M24 all"]
    data["M96"]["grade"] = 1
    with pytest.raises(ValueError):
        rules(data)


def test_unconfirmed_is_not_a_positive():
    result = summarize(
        [
            ("x", True, True, True, False, True),
            ("y", True, False, True, True, False),
            ("z", True, True, True, True, True),
            ("w", False, False, False, False, False),
        ]
    )
    assert result["n"] == 4 and result["valid"] == 3
    assert result["precision"] == result["retention"] == 0.5
    assert result["missed"] == result["unconfirmed"] == result["split"] == 1


def test_no_author_sensitivity_when_undefined():
    rows = [(i, True, False, True, True, True) for i in range(25)] * 12
    no = summarize(rows, interval=True)
    assert no["precision_interval"] == [0, 0] and no["precision"] is None and not no["candidate"]
    yes = summarize([(i, True, True, True, True, True) for i in range(25)] * 12, interval=True)
    assert yes["candidate"] and yes["precision"] == 1
