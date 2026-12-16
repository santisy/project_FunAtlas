"""Public validation summaries use no model, database or private source material."""

import csv
import io
import json
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.studio.community_validation import audit

ROOT = Path(__file__).resolve().parents[2]
LEDGER = ROOT / "eval/v04/field/admission-validation.tsv"
HASH = "39486584b61eb26f242eb29c539d20072f0338d0de1860ca917ca7138f0951e8"


def mutate(row_id, **fields):
    table = list(csv.DictReader(LEDGER.read_text().splitlines(), delimiter="\t"))
    table[row_id].update(fields)
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=table[0].keys(), delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(table)
    return out.getvalue().encode()


def test_released_ledger_and_aggregate():
    report = audit(LEDGER.read_bytes(), HASH)
    whole = report["overall"]
    assert (whole["input_size"], whole["excluded"], whole["pool_size"]) == (11791, 96, 11695)
    assert (whole["games"], whole["source_keys"], whole["selected"]) == (86, 96, 96)
    assert (whole["passes"], whole["holds"], whole["faithful_and_useful"]) == (62, 34, 72)
    assert whole["fields"]["scope"] == {"ok": 87, "available": 96}
    assert whole["fields"]["stance"] == {"ok": 38, "available": 44}
    assert whole["held_for_attachment_only"] == 10
    assert whole["without_assessable_attachments"] == 0
    assert {k: v["passes"] for k, v in report["cells"].items()} == {
        "deckbuilder/en": 15,
        "deckbuilder/zh": 13,
        "deckbuilder/patch": 19,
        "deckbuilder/forum": 15,
    }


def test_previous_ledger_works_without_input_counts():
    whole = audit((LEDGER.parent / "validation.tsv").read_bytes())["overall"]
    assert (whole["games"], whole["pool_size"], whole["passes"]) == (81, 9389, 56)
    assert "input_size" not in whole


def test_standalone_from_empty_directory(tmp_path):
    # The verifier must remain usable when no package or authenticated service is available.
    script = tmp_path / "verify.py"
    script.write_bytes((ROOT / "scripts/studio/community_validation.py").read_bytes())
    data = tmp_path / "public.tsv"
    data.write_bytes(LEDGER.read_bytes())
    result = subprocess.run(
        [sys.executable, "-I", "-S", str(script), str(data), "--sha256", HASH],
        check=True,
        capture_output=True,
        text=True,
        cwd=tmp_path,
    )
    assert json.loads(result.stdout) == audit(data.read_bytes())


@pytest.mark.parametrize(
    ("field", "value", "expected"),
    [
        ("rank", "2", "rank"),
        ("pool_size", "10", "pool size"),
        ("stratum", "wiki", "sampling cell"),
        ("topic", "fail", "classification"),
        ("attachments", "fail", "attachments"),
        ("scope", "fail", "statement"),
        ("decision", "hold", "decision"),
        ("concern", "scope", "concerns"),
        ("operator", "ok", "availability"),
        ("condition", "unknown", "availability"),
        ("reason", "", "rationale"),
        ("seed", "other", "seed"),
    ],
)
def test_inconsistent_decision_is_rejected(field, value, expected):
    with pytest.raises(ValueError, match=expected):
        audit(mutate(0, **{field: value}))


def test_digest_rejects_changed_rationale():
    with pytest.raises(ValueError, match="digest"):
        audit(mutate(0, reason="Another valid statement."), HASH)
