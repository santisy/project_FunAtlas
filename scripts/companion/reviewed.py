"""Resolve only named statements in a reviewed set of previously published paraphrases."""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path

from funatlas.studio.revisions import code
from research.decision_evidence.formatting.privacy import hold
from research.decision_evidence.lab.library import Released
from research.decision_evidence.transfer.corpus import admissible

REVIEW = Path(__file__).with_name("reviewed.tsv")
PIN = "daa44ac41f2bac5e65bd6d5e1e8f88a97cb37bc14612c57a65d9b803b116911b"


def outside_ok(title: str, text: str) -> bool:
    return admissible(text) and not hold(text) and admissible(title + " game") and not hold(title)


def restored(book: Released) -> frozenset[str]:
    """The supplemental view is for local inspection. The hosted screen never uses it."""
    raw = REVIEW.read_bytes()
    if sha256(raw).hexdigest() != PIN:
        raise ValueError("Unexpected supplemental source decisions.")
    checked = set()
    permitted = set()
    for line in raw.decode("ascii").splitlines()[1:]:
        key, stamp, decision = line.split("\t")
        note = book.pack.notes[key]
        if (
            key in checked
            or key in book.allowed
            or book.docs[key]["role"] != "player"
            or book.docs[key]["allowed"]
            or decision not in {"show", "hold"}
            or code([key, note.digest, note.span.sha256, note.statement, note.limit]) != stamp
        ):
            raise ValueError("A supplemental source changed.")
        checked.add(key)
        if decision == "show":
            permitted.add(key)
    if checked != {k for k, v in book.docs.items() if v["role"] == "player" and not v["allowed"]}:
        raise ValueError("The supplemental source review is incomplete.")
    return frozenset(permitted)
