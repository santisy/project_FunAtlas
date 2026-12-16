"""Offline checks against the two public v0.4 request commitments."""

import csv
import json
from collections import Counter
from dataclasses import FrozenInstanceError
from hashlib import sha256
from pathlib import Path

import pytest

from funatlas.studio.engine import Request
from research.maker_workflows import development_cases as development

ROOT = Path(__file__).resolve().parents[2]
MAKERS = ROOT / "research/maker_questions"
DESIGNS = ROOT / "eval/v04/first-turn"


def digest(value):
    data = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return sha256(data.encode()).hexdigest()


def test_frozen_cases_and_separate_criteria():
    cases = development.cases()
    assert isinstance(cases, tuple)
    assert Counter(case.group for case in cases) == {"maker_questions": 20, "first_turn": 24}
    assert len({case.id for case in cases}) == len({case.question for case in cases}) == 44
    with (MAKERS / "briefs.tsv").open(encoding="utf-8", newline="") as source:
        makers = list(csv.DictReader(source, delimiter="\t"))
    designs = json.loads((DESIGNS / "cases.json").read_bytes())
    expected = {row["id"]: row["criterion"] for row in makers}
    expected.update({f"f{i:02}": row["criterion"] for i, row in enumerate(designs, 1)})
    assert [case.id for case in cases] == list(expected)
    criteria = development.criteria()
    assert criteria == expected
    for case in cases:
        assert criteria[case.id] not in repr(case)
        params = case.parameters()
        assert criteria[case.id] not in json.dumps(params)
        assert params.pop("new_project") is True
        assert Request.model_validate(params).model_dump(exclude_unset=True) == params
    with pytest.raises(FrozenInstanceError):
        cases[0].question = "Changed"
    with pytest.raises(TypeError):
        criteria[cases[0].id] = "Changed"
    cases[0].parameters().clear()
    assert cases[0].parameters()["question"] == cases[0].question


def test_registered_player_account_requests():
    registration = json.loads((MAKERS / "seal.json").read_bytes())
    assert registration["files"]["briefs.tsv"] == development._BRIEFS_SHA256
    pairs = []
    for i, case in enumerate(development.cases()[:20]):
        assert case.group == "maker_questions"
        params = case.parameters()
        assert params == dict(
            question=case.question, genre=case.genre, channel="players", new_project=True
        )
        # Rebuild the original alternating edition order only to check the published hash.
        base_first = (i % 4 in (0, 3)) != bool(i // 4 % 2)
        for arm in ("base", "update") if base_first else ("update", "base"):
            pairs.append(dict(id=case.id, arm=arm, request=params))
    assert digest(pairs) == registration["request_order"]


def test_registered_design_requests():
    registration = json.loads((DESIGNS / "registration.json").read_bytes())
    assert registration["files"]["eval/v04/first-turn/cases.json"] == development._DESIGNS_SHA256
    requests = []
    for case in development.cases()[20:]:
        assert case.group == "first_turn"
        params = case.parameters()
        assert params.pop("new_project") is True
        assert params == dict(
            question=case.question,
            genre=case.genre,
            brief=case.brief,
            observation=case.observation,
        )
        requests.append(Request.model_validate(params).model_dump())
    assert digest(requests) == registration["requests"]


@pytest.mark.parametrize("source", [MAKERS / "briefs.tsv", DESIGNS / "cases.json"])
def test_changed_public_input_invalidates_both_views(monkeypatch, source):
    read = Path.read_bytes

    def altered(path):
        return read(path) + (b" " if path == source else b"")

    monkeypatch.setattr(Path, "read_bytes", altered)
    for load in (development.cases, development.criteria):
        with pytest.raises(ValueError, match="Public development input changed"):
            load()
