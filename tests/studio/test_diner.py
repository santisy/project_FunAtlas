"""Regression tests for the mistakes that allowed an unusable v0.2 comparison."""

import json
import shutil

import pytest
from pydantic import ValidationError

from funatlas.db import database
from funatlas.encoder_assets import MODEL_REV
from funatlas.studio.depth import CURRENT, DEPTH, current_pack
from funatlas.studio.indexing import edition_id, publish
from funatlas.studio.lookup import Lookup, lookup
from funatlas.studio.service import open_library


@pytest.fixture(scope="module")
def latest():
    return current_pack()


def test_delta_is_append_only_and_reconciled(latest, pack):
    assert latest.plan.pack == CURRENT != pack.plan.pack
    assert latest.catalog == pack.catalog
    assert latest.notes.items() >= pack.notes.items()
    assert latest.changes.items() >= pack.changes.items()
    assert len(latest.notes) - len(pack.notes) == 106
    assert len(latest.changes) - len(pack.changes) == 96
    assert len(latest.games) == 40
    assert (
        edition_id(latest, MODEL_REV)
        == "5be92e504927b84632147d31e3019ecdfee079a9004632611fce4774a9921c52"
    )


def test_reject_wrong_parent_and_repeated_note(tmp_path):
    delta = tmp_path / "delta"
    shutil.copytree(DEPTH, delta)
    label = delta / "manifest.json"
    old = label.read_bytes()
    label.write_text(json.dumps({**json.loads(old), "base": "0" * 64}))
    with pytest.raises(ValueError, match="different source edition"):
        current_pack(delta)
    label.write_bytes(old)
    notes = delta / "notes.jsonl"
    notes.write_bytes(notes.read_bytes() + notes.read_bytes().splitlines()[0] + b"\n")
    with pytest.raises(ValueError, match="Duplicate"):
        current_pack(delta)


@pytest.mark.parametrize("limit", [0, 17, True, "9"])
def test_realistic_search_page_size(limit):
    assert Lookup(query="  ", limit=10).query == ""
    with pytest.raises(ValidationError):
        Lookup(query="draw", limit=limit)


@pytest.mark.db
def test_exact_and_relaxed_evidence_are_distinct(store, latest):
    with database(store) as pool, pool.connection() as conn:
        publish(conn, latest, None)
    with open_library(store, current=True) as lib, open_library(store) as previous:
        assert lib.edition != previous.edition
        assert lookup(lib, Lookup(query="  ")).status == "needs_scope"
        exact = lookup(lib, Lookup(query="", phase="draw", operator="guarantee", limit=10))
        assert exact.status == "matches" and exact.exact_count == len(exact.results) > 0
        for row in exact.results:
            change = lib.pack.changes[row.key]
            assert (change.phase, change.operator) == ("draw", "guarantee")
        loose = lookup(lib, Lookup(phase="play", operator="refund"))
        assert loose.status == "alternatives_only" and not loose.results and loose.exact_count == 0
        assert loose.related and all(
            r.operator == "refund" and r.phase != "play" and r.differs for r in loose.related
        )
        app = next(iter(latest.games))
        scoped = lookup(lib, Lookup(phase="play", operator="refund", app=app))
        assert all(lib.pack.apps[r.citation.key] == app for r in scoped.related)
        absent = lookup(lib, Lookup(query="gnarlbuddyramen", kind="report"))
        assert absent.status == "uncovered" and not absent.results and not absent.related


def test_completed_trial_rejects_unused_service_and_fabricated_receipts(latest):
    from scripts.studio import diner_audit as audit
    from scripts.studio.diner_site import RECORDS, TRIAL, pair
    from scripts.studio.host import digest

    html, catalog = pair(online=True)
    assert len(catalog) == 1 and "Midnight Noodle Club" in html
    games = next(iter(catalog.values()))
    assert sorted(g["successfulCalls"] for g in games) == [0, 6]
    assert 'sandbox="allow-scripts"' in html and "allow-same-origin" not in html
    protocol = audit.read(TRIAL / "protocol.json")
    connected = next(i for i, a in enumerate(protocol["arms"], 1) if a["tools"])
    tag = f"slot-{connected}"
    slot = TRIAL / tag
    log = audit.lines(slot / "final/events.jsonl")
    delivered = audit.read(slot / "draft/player/report.json")
    final = audit.read(slot / "final/player/report.json")
    revision = [e["time"] for e in log if e["kind"] == "userMessage"][-1]
    with pytest.raises(ValueError, match="Unexpected service"):
        audit.research(slot, log, False, revision, latest, delivered)
    calls = [e for e in log if e.get("server") == "funatlas"]
    advice = audit.read(slot / "responses/001.json")["structuredContent"]
    with pytest.raises(ValueError, match="Missing Flash"):
        audit.answer({**advice, "receipts": []}, latest)
    with pytest.raises(ValueError, match="Missing or wrong handoff"):
        audit.research(slot, log, True, revision, latest, final)
    calls[0]["status"] = "failed"
    with pytest.raises(ValueError, match="Failed FunAtlas"):
        audit.research(slot, log, True, revision, latest, delivered)
    calls[0]["status"] = "completed"
    calls[0]["reply_sha256"] = digest(None)
    with pytest.raises(ValueError, match="Response drift"):
        audit.research(slot, log, True, revision, latest, delivered)
    alternative = audit.read(RECORDS / tag / "alternative.json")
    audit.alternative(final, alternative)
    alternative["moves"][1]["before"] = digest(None)
    with pytest.raises(ValueError, match="Broken replay"):
        audit.alternative(final, alternative)


def test_distinct_author_inputs_and_art_checks():
    from scripts.studio import diner_audit as audit
    from scripts.studio.diner_site import TRIAL

    protocol = audit.read(TRIAL / "protocol.json")
    audit.inputs(protocol)
    wrong = protocol["arms"][1] | {"thread_sha256": protocol["arms"][0]["thread_sha256"]}
    with pytest.raises(ValueError, match="Reused context"):
        audit.inputs({**protocol, "arms": [protocol["arms"][0], wrong]})
    with pytest.raises(ValueError, match="Different revision"):
        audit.inputs({**protocol, "review_sha256": "0" * 64})
    protocol["assets"][0]["sha256"] = "0" * 64
    with pytest.raises(ValueError, match="Changed input artwork"):
        audit.inputs(protocol)


def test_explicit_request_for_two_dated_mechanisms():
    from funatlas.studio.design_search import patch_request
    from scripts.studio.arena_site import read
    from scripts.studio.diner_site import RECORDS

    result = read(RECORDS / "recheck.json")
    assert result["focus"] == patch_request(result["question"])
    assert not patch_request("I have an ingredient card. When should the ladle reset?")
    assert "grid-patch02-v3-07" not in result["original"]
    assert {"grid-patch02-v3-07", "dice-patch02-a"} <= set(result["revised"][:4])


def test_browser_dialogue_and_source_boundaries(latest):
    from funatlas.studio.engine import transfer_question
    from scripts.studio.diner_audit import answer
    from scripts.studio.diner_site import RECORDS, read

    prior = read(RECORDS / "studio-dialogue.json")
    current = read(RECORDS / "studio-checked.json")
    assert current["sample"] == prior["sample"] and prior["pinned"] == current["pinned"]
    assert current["restored"] == 2 and not current["errors"]
    assert not transfer_question(prior["turns"][0]["references"][0]["connection"])
    for i, body in enumerate(current["turns"], 1):
        assert answer(body, latest)
        assert current["pinned"] in body["retrieved"]
        assert body["turn"] == i and body["transfer_questions"]
        assert all(transfer_question(r["connection"]) for r in body["references"])
        assert not any(k in body["answer"] for k in body["retrieved"])
    assert current["turns"][1]["revision"]


def test_studio_browser_evidence_is_gated_by_exact_build():
    from scripts.studio.diner_release import browser_proof
    from scripts.studio.diner_site import RECORDS, read

    for name in ("chromium", "webkit"):
        proof = read(RECORDS / "browser" / (name + ".json"))
        with pytest.raises(ValueError, match="different viewer"):
            browser_proof(proof, "changed", "old", proof["pair"])


def test_transfer_requires_one_question():
    from funatlas.studio.engine import transfer_question

    assert transfer_question("Could a small hand make the same tradeoff meaningful?")
    assert not transfer_question("The reward always helps.")
    assert not transfer_question("It always helps. What else?")
    assert not transfer_question("Why? When?")


def test_source_statement_never_comes_from_model_or_limit(latest):
    from funatlas.studio.discovery import cite
    from funatlas.studio.engine import bind_statements, writing_prompt
    from scripts.studio.diner_site import RECORDS, read

    case = read(RECORDS / "citation-failure.json")
    note = cite(latest, case["source"]["key"])
    assert note.model_dump() == case["source"]
    wrongly_quoted = case["sessions"][1]["observed_wrong_excerpt"]
    assert wrongly_quoted == note.limit and wrongly_quoted not in note.statement
    assert '"excerpt"' not in writing_prompt(True) and '"excerpt"' in writing_prompt(False)
    for extra in [{}, {"excerpt": wrongly_quoted}, {"excerpt": "Forged statement."}]:
        data = {"references": [{"key": note.key, **extra}]}
        bind_statements(data, [case["source"]])
        assert data["references"][0]["excerpt"] == note.statement
    for refs in [
        [{"key": "unseen"}],
        [None],
        [{"key": [note.key]}],
        [{"key": note.key}] * 2,
        "oops",
    ]:
        with pytest.raises(ValueError):
            bind_statements({"references": refs}, [case["source"]])


def test_current_dialogue_proofs_reject_changed_excerpts(latest):
    from scripts.studio.diner_audit import answer
    from scripts.studio.diner_site import RECORDS, read

    current = read(RECORDS / "studio-final.json")
    for body in current["turns"]:
        assert body["citation_mode"] == "record"
        assert answer(body, latest)
        body["references"][0]["excerpt"] = body["sources"][0]["statement"][:10]
        with pytest.raises(ValueError, match="Unsupported citation"):
            answer(body, latest)


def test_rule_review_boundaries_and_replay():
    from funatlas.studio.engine import transfer_question
    from scripts.studio.diner_rules import validate
    from scripts.studio.diner_site import RECORDS, read

    assert not transfer_question("Would this be free once per reward, as in this change?")
    assert not transfer_question("Would a coin be scarce, as Intel is here?")
    assert transfer_question("When can a player spend their last coin?")
    rows = read(RECORDS / "rule-review.json")
    validate(rows)
    rows[0]["concern"]["quote"] = "This sentence never appeared."
    with pytest.raises(ValueError, match="proposal field"):
        validate(rows)
    rows[0]["receipts"][0]["input_sha256"] = "f" * 64
    with pytest.raises(ValueError, match="review input"):
        validate(rows)


def test_conditional_payment_matches_exhaustive_spending():
    from itertools import product

    from funatlas.studio.draws import Draw, odds
    from funatlas.studio.engine import pair_budget

    simple = Draw(deck=4, hand=2, a=1, b=1, energy=3)
    assert pair_budget(odds(simple.model_copy(update={"hand": 1}))) is None
    assert pair_budget(odds(simple.model_copy(update={"flex": 1}))) is None
    for a, b, e in product(range(5), range(5), range(7)):
        proof = pair_budget(odds(simple.model_copy(update={"cost_a": a, "cost_b": b, "energy": e})))
        assert proof is not None
        valid = [x for x in range(e + 1) if e - x >= a and e - x - a >= b]
        assert proof.max_unrelated_spend == max(valid, default=None)
        assert proof.first_blocking_spend == next((x for x in range(e + 1) if x not in valid), None)
        assert proof.after_a == (e - a if e >= a else None)
        assert proof.after_b == (e - a - b if 0 in valid else None)
