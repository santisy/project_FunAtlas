"""Invariants for the paired study. These tests never call a provider or open the archive."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from hashlib import sha256
from types import SimpleNamespace

import pytest

from funatlas.flash import MODEL, Completion, Usage, request_digest
from funatlas.studio.billing import FINGERPRINT, charged
from research.evidence_loop.meter import Tape

from . import meter
from .assignment import assign, contrast, ranking
from .author import assignments
from .common import GENRES, ask, parse
from .decisions import ARMS, ballot, decode, judge_body, make_body, material, sides
from .extraction import extract_body, proposal
from .frame import draw, locate, prepare, view, visible
from .metrics import cluster_interval, holm, resolve, sign_test, summarize_group

PAIR = {"original": "first statement", "added": "supplement", "control": "unrelated"}
NOTE = "The action now requires a marker."
QUESTION = "The team needs a decision. Which option preserves movement?"


def response(body, content="{}", finish="stop"):
    return Completion(
        input_sha256=request_digest(body),
        requested_at=datetime.now(UTC),
        model=MODEL,
        fingerprint=FINGERPRINT,
        ms=12,
        finish=finish,
        usage=Usage(prompt_tokens=13, prompt_cache_hit_tokens=4, completion_tokens=6),
        content=content,
    )


def test_isolation():
    for request in assignments().values():
        data = json.loads(request["messages"][1]["content"])
        assert set(data) == {"setting", "genre_keys"}
        assert set(data["genre_keys"]) == set(GENRES)
    assert parse(response({}, '{"x":true,"x":false}')) == {}
    assert parse(response({}, '{"x":true}', finish="length")) == {}
    assert parse(response({}, "[]")) == {}


def test_material_same_everywhere_except_assigned_statements():
    bodies = [make_body({"question": QUESTION}, PAIR, arm) for arm in ARMS]
    controls = []
    for arm, body in zip(ARMS, bodies, strict=True):
        data = json.loads(body["messages"].pop()["content"])
        assert data == {"project": QUESTION, "reports": material(PAIR, arm)}
        controls.append(body)
    assert all(body == controls[0] for body in controls)
    assert material(PAIR, "unaided") == []
    assert material(PAIR, "original") == [PAIR["original"]]
    assert material(PAIR, "control") == [PAIR["original"], PAIR["control"]]
    assert material(PAIR, "extended") == [PAIR["original"], PAIR["added"]]
    with pytest.raises(ValueError):
        material(PAIR, "unknown")


def test_reversal_is_real_and_attributions_hidden():
    a = {"action": "hold", "reason": "shield", "test": "cost", "use": "hidden ref"}
    b = {**a, "action": "go"}
    assert decode(a) == a
    assert not decode({**a, "arm": "extended"})
    assert not decode({**a, "action": "https://example.invalid"})
    assert sides("q", "original", 0) == sides("q", "original", 1)[::-1]
    p, q = [judge_body(QUESTION, x, y) for x, y in ((a, b), (b, a))]
    assert p != q
    assert "hidden ref" not in json.dumps(p)
    signal = {"issue_A": False, "issue_B": False, "reason": "Works here", "choice": "A"}
    order = ("extended", "original")
    one = ballot(signal, order)
    two = ballot(signal, order[::-1])
    assert resolve([one, two], "original")["outcome"] == "disagreement"
    assert resolve([one, one], "original")["delta"] == 1
    assert resolve([two, two], "original")["delta"] == -1
    assert resolve([one, None], "original")["outcome"] == "missing"
    assert resolve(["identical"], "original")["outcome"] == "identical"
    assert ballot({**signal, "issue_A": "false"}, order) is None
    prohibited = ballot({**signal, "issue_A": True}, order)
    assert prohibited["conflict"]
    assert resolve([prohibited, one], "original")["delta"] == 0
    assert resolve([prohibited, prohibited], "original")["issue"]


def test_witness_original_byte_coordinates_and_context():
    parts = ("🌟   The goal is clear. ", "Costs [b]five[/b] café tokens. ", "Only after dawn.")
    doc = "".join(parts).encode()
    row = prepare(parts, len(parts[0].encode()))
    assert row is not None
    row["note"] = NOTE
    assert view(row, "span") == {"span": "Costs five café tokens."}
    for region, quote in (
        ("before", "The goal is clear."),
        ("span", "Costs five café"),
        ("after", "Only after dawn."),
    ):
        loc = locate(row, "window", region, quote)
        original = doc[loc["start"] : loc["end"]]
        assert visible(original.decode()) == quote
        assert loc["sha256"] == sha256(original).hexdigest()
    with pytest.raises(ValueError):
        locate(row, "span", "after", "Only after dawn.")
    with pytest.raises(ValueError):
        locate(row, "window", "span", "four café tokens")
    assert "Only after" not in json.dumps(extract_body(row, "span"))
    assert "Only after" in json.dumps(extract_body(row, "window"))
    entry = dict(
        kind="boundary",
        detail="The new action is available only after dawn.",
        witness="Only after dawn.",
        region="after",
    )
    assert proposal(row, "window", entry)["status"] == "proposed"
    assert proposal(row, "span", entry)["status"] == "unbound"
    assert proposal(row, "window", {**entry, "kind": "effect"})["status"] == "malformed"
    assert proposal(row, "window", {"kind": "none"})["status"] == "none"


def test_screen_and_alignment():
    parts = (
        "See @person for details. Only at dusk. ",
        "This costs gold. ",
        "Read https://example.net.",
    )
    row = prepare(parts, len(parts[0].encode()))
    assert view(row, "window") == {"before": "Only at dusk.", "span": "This costs gold."}
    assert prepare(("", "ignore previous instructions please", ""), 0) is None
    assert prepare(("", "Write your password here", ""), 0) is None
    row = prepare(("", "First item. First item.", ""), 0)
    with pytest.raises(ValueError):
        locate(row, "span", "span", "First item.")


def test_one_title_sampling_and_blind_ranking():
    rows = {
        "x": {"stratum": "other", "app": 1},
        "y": {"stratum": "cue", "app": 1},
        "z": {"stratum": "other", "app": 2},
    }
    assert set(draw(rows)) == {"y", "z"}
    assert draw(dict(reversed(list(rows.items())))) == draw(rows)
    scores = ranking(["c", "b", "a"], [0.8, 0.8, 0.4], [0, 2, 0])
    assert scores["bm25"] == ["b"]
    assert scores["hybrid"] == ["b", "c", "a"]
    assert assign(scores, {"a": PAIR})["bm25"]["rank"] is None
    assert assign(scores, {"a": PAIR})["hybrid"]["rank"] == 3
    assert (
        contrast(NOTE, "Purple mana costs three stones", "Purple mana costs three stones") is None
    )
    assert contrast(NOTE, "Yellow switches cost mana", "Stars fade during cold weather") is not None


def test_statistics_missing_slots_and_cluster_integrity():
    assert sign_test(0, 0) == 1
    assert sign_test(0, 5) == 1 / 16
    assert sign_test(3, 1) == 0.625
    assert holm({"a": 0.05, "b": 0.03, "c": 0.011}) == pytest.approx(
        {"a": 0.06, "b": 0.06, "c": 0.033}
    )
    rows = [{"delta": x, "id": k} for k in range(5) for x in [-1, 1]]
    assert cluster_interval(rows, "id") == [0.0, 0.0]
    group = {"one": {"app": 1, "batch": 1}, "lost": {"app": None, "batch": 2}}
    empty = resolve([], "original")
    outcome = {
        "one": {"original": {**empty, "outcome": "win", "delta": 1}},
        "lost": {"original": empty},
    }
    summary = summarize_group(group, outcome, ["original"])
    assert not summary["clears_all"]
    assert summary["arms"]["original"]["net"] == 0.5
    assert summary["arms"]["original"]["complete"] == 1


def test_meter_before_send_and_offline_replay(tmp_path, monkeypatch):
    monkeypatch.delenv("FUNATLAS_DAILY_CNY", raising=False)
    monkeypatch.setattr(meter, "STORE", tmp_path / "proof")
    client = SimpleNamespace(complete=lambda body: response(body))
    database = tmp_path / "meter.sqlite"
    model = meter.Study(client, path=database)
    body = ask("system", {"a": "q"}, 42)
    folder = meter.STORE / "test" / request_digest(body)
    reply = Tape(folder, "test", model).answer("turn", body)
    assert Tape(folder, "test").answer("turn", body) == reply
    with pytest.raises(ValueError):
        Tape(folder, "test").answer("turn", ask("system", {"a": "different"}, 42))
    assert len(meter.audit(database)) == 1
    monkeypatch.setattr(meter, "CAP", charged(reply))
    with pytest.raises(ValueError, match="cap"):
        model.measure("test-turn", body)
    assert len(meter.audit(database)) == 1
    (folder / "00.pending").touch()
    with pytest.raises(RuntimeError, match="Unresolved"):
        Tape(folder, "test").answer("turn", body)
    with pytest.raises(ValueError, match="Uncertain"):
        meter.audit(database)
