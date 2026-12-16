"""Verify the same one-key receipt reader that ships in the data-only archive."""

import csv
import json
from hashlib import sha256

import pytest

from scripts.studio.field.lineage import SHEETS, trace


def stamp(path):
    return sha256(path.read_bytes()).hexdigest()


def lines(path, *records):
    path.write_text("".join(json.dumps(x) + "\n" for x in records))


def seal(ledger, field):
    lines(field / "manifest.json", {"observations_sha256": stamp(field / "observations.jsonl")})
    lines(
        ledger / "audit.json",
        {
            "revision": stamp(field / "manifest.json"),
            "files": {p.name: stamp(p) for p in ledger.iterdir() if p.name != "audit.json"},
        },
    )


def receipt(name):
    return {
        "input_sha256": sha256(name.encode()).hexdigest(),
        "response_sha256": sha256((name + "-out").encode()).hexdigest(),
        "model": "fixture",
        "fingerprint": "fixture",
        "requested_at": "2026-01-01T00:00:00Z",
        "finish": "stop",
        "usage": {"prompt_tokens": 40},
    }


@pytest.fixture
def bundled(tmp_path):
    ledger = tmp_path / "audit"
    ledger.mkdir()
    field = tmp_path / "field"
    field.mkdir()
    lines(field / "observations.jsonl", {"app": 9, "note": {"key": "k1"}})
    check = receipt("align")
    with (ledger / "decisions.tsv").open("w", newline="") as output:
        w = csv.writer(output, delimiter="\t")
        w.writerow(
            [
                "key",
                "app",
                "stage",
                "sample",
                "batch",
                "assessment",
                "alignment",
                "entailment",
                "outcome",
                "check",
                "verifier",
            ]
        )
        for key, why in [("k10", "editorial"), ("k1", "published")]:
            w.writerow(
                [key, 9, "steam", "en-up", "b1", "pass", "ok", "", why, check["input_sha256"], ""]
            )
    lines(
        ledger / "sampling.jsonl", {"app": 9, "stage": "steam", "batches": ["b1"], "candidates": 2}
    )
    lines(ledger / "refinement.jsonl")
    lines(
        ledger / "receipts.jsonl",
        {"batch": "b10", "calls": [receipt("unrelated")]},
        {"batch": "b1", "calls": [receipt("extract")]},
        {"alignment": check},
    )
    lines(
        ledger / "admission.jsonl",
        dict(receipt("judge"), mode="test", judgments=[["k10", "scope"], ["k1", "pass"]]),
    )
    lines(
        ledger / "precision.jsonl",
        {
            "key": "k1",
            "checks": [
                {"key": "k1", "method": "test", "verdict": "pass", "calls": [receipt("end")]}
            ],
        },
    )
    for name in SHEETS:
        (ledger / f"{name}.tsv").write_text("key\tdecision\treason\n")
    (ledger / "split-retries.tsv").write_text("key\tinitial\tintermediate\tterminal\n")
    (ledger / "diagnosis.tsv").write_text("key\toriginal\treason\nk1\tpass\tnone\n")
    (ledger / "holds.tsv").write_text("key\treason\nk10\tMissing a condition\n")
    seal(ledger, field)
    return ledger, field


def test_trace_uses_exact_keys_and_shared_batch_ids(bundled):
    kept = trace(*bundled, "k1")
    assert kept["record"]["app"] == 9
    assert kept["checks"]["admission-test"] == "pass"
    assert kept["checks"]["precision-test"] == "pass"
    assert kept["receipts"]["batch-1"] == receipt("extract")
    assert kept["assessments"] == [{"sheet": "diagnosis", "decision": "pass", "reason": "none"}]
    rejected = trace(*bundled, "k10")
    assert rejected["record"] is None
    assert rejected["checks"]["admission-test"] == "scope"
    assert rejected["assessments"][0]["decision"] == "hold"
    assert rejected["receipts"]["alignment"] == receipt("align")


def test_trace_keeps_both_failed_ancestors_without_claiming_a_verdict(bundled):
    ledger, field = bundled
    digests = []
    with (ledger / "receipts.jsonl").open("a") as stream:
        for name in ("initial", "intermediate", "leaf"):
            call = receipt(name)
            if name != "leaf":
                call["finish"] = "length"
            digests.append(call["input_sha256"])
            print(json.dumps({"entailment": call}), file=stream)
    with (ledger / "split-retries.tsv").open("a") as stream:
        print("k1", *digests, sep="\t", file=stream)
    seal(ledger, field)
    with pytest.raises(ValueError, match="Split lineage"):
        trace(*bundled, "k1")
    decisions = ledger / "decisions.tsv"
    decisions.write_text(decisions.read_text().rstrip("\n\t") + "\t" + digests[-1] + "\n")
    seal(ledger, field)
    result = trace(*bundled, "k1")
    assert result["receipts"]["entailment"]["input_sha256"] == digests[-1]
    assert result["receipts"]["split-initial"]["finish"] == "length"
    assert result["receipts"]["split-intermediate"]["finish"] == "length"
    assert "split-initial" not in result["checks"]


@pytest.mark.parametrize("key", ["k", "k100", "../k1", "", "K1"])
def test_trace_refuses_unknown_or_partial_keys(bundled, key):
    with pytest.raises(ValueError):
        trace(*bundled, key)


@pytest.mark.parametrize(
    "file,reason",
    [
        ("receipts.jsonl", "Missing upstream"),
        ("observations.jsonl", "disagree"),
        ("precision.jsonl", "Missing final"),
    ],
)
def test_trace_fails_closed_on_tampering_or_broken_join(bundled, file, reason):
    ledger, field = bundled
    path = (field if file == "observations.jsonl" else ledger) / file
    path.write_text("")
    with pytest.raises(ValueError, match="File changed"):
        trace(*bundled, "k1")
    seal(*bundled)
    with pytest.raises(ValueError, match=reason):
        trace(*bundled, "k1")
