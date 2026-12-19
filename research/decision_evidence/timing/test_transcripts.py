"""Detect substituted histories and reordered responses without trusting the report summary."""

import pytest

from ..replay import load
from .transcripts import validate
from .walkthrough import describe


def test_response_receipts():
    assert validate(load) == 29


@pytest.mark.parametrize(
    ("family", "index", "key", "wrong"),
    [
        ("outcomes", 21, "status", "same_outcomes"),
        ("timing", 2, "move", 5),
        ("timing", 2, "closed_endings", 0),
        ("timing", 1, "receipt", "0" * 64),
        ("timing", 9, "error", False),
    ],
)
def test_corrupt_result(family, index, key, wrong):
    def altered(name):
        data = load(name)
        if name == "mcp-" + family:
            data["calls"][index]["result"][key] = wrong
        return data

    with pytest.raises(ValueError):
        validate(altered)


def test_wrong_arguments():
    def altered(name):
        data = load(name)
        if name == "mcp-timing":
            data["calls"][1]["arguments"]["tree"]["positions"]["count"] -= 1
        return data

    with pytest.raises(ValueError, match="browser export"):
        validate(altered)


def test_example_readouts():
    archive = load("mcp-timing")["calls"]
    result = describe("neighbors", archive[2]["result"])
    assert "on move 3" in result and "0 of 16" in result
    assert "22441" in result and "22124" in result and "22113" in result
    assert "Every highest" in result and "later button" in result
    assert "ties" in describe("neighbors", archive[3]["result"])
    assert "succeeds" in describe("neighbors", archive[5]["result"])
    result = describe("spoon", archive[22]["result"])
    assert "on move 2" in result and "0 of 64" in result and "Nori can no longer" in result
