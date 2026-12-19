"""The document removal diagnostic never adds or replaces a judgment."""

from copy import deepcopy

import pytest

from research.companion import withdrawal as audit


def sample():
    rows, grades, receipts = [], [], []
    for q, n in enumerate((0, 1, 4)):
        sizes = {"plain": 4, "companion": 4, "withheld": n, "unaided": 0}
        arms = {arm: {"rows": [1] * k} for arm, k in sizes.items()}
        rows.append({"arms": arms, "test": "fact", "task": {"id": q, "genre": "idle"}})
        labels = {arm: {"status": "correct" if n2 == 4 else "unknown"} for arm, n2 in sizes.items()}
        grades.append({"id": q, "arms": labels})
        for arm, k in sizes.items():
            receipts.append(
                {
                    "id": q,
                    "stage": "fact-" + arm,
                    "reply": {
                        "input_sha256": str(k) + ("alt" if n and arm == "withheld" else ""),
                        "content": arm,
                    },
                }
            )
    return {"inputs": {"cases": rows}, "receipts": receipts}, grades


def test_empty_context_and_equal_size_are_reported_separately():
    bundle, grades = sample()
    report = audit.partition(bundle, grades, "fact")
    assert report["empty_after_removal"]["n"] == 1
    assert report["other_notes_remain"]["n"] == 2
    assert report["four_notes_in_both"]["hits"] == {
        "plain": 1,
        "companion": 1,
        "withheld": 1,
        "unaided": 0,
    }
    assert report["unaided_vs_withheld"] == {"same_request": 1, "also_same_reply_text": 0}


def test_reject_duplicate_receipts_and_changed_masking():
    bundle, grades = sample()
    clone = deepcopy(bundle)
    clone["receipts"].append(clone["receipts"][0])
    with pytest.raises(ValueError, match="Repeated receipt"):
        audit.partition(clone, grades, "fact")
    bundle["receipts"][2]["reply"]["input_sha256"] = "changed"
    with pytest.raises(ValueError, match="Unexpected masking"):
        audit.partition(bundle, grades, "fact")
