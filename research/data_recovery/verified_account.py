"""Produce an attributed proposal only when both providers can defend its individual details."""

import math
import re
from pathlib import Path

from scripts.studio.field import decision_screen

from . import atomic, cards, detail_check, fidelity, grounding, short_trial, specific
from .cards import Card
from .inventory import resolve
from .queue import file_hash
from .reading import Item
from .routing import scheduling

FIRST_PERSON = re.compile(r"\b(?:i|mine|my|myself|we|our|ours|us|ourselves)\b|我|本人", re.I)
MINIMUM = {
    "actor": 0.80,
    "strength": 0.80,
    "details": 0.80,
    "logic": 0.80,
    "mode": 0.80,
    "interaction": 0.75,
    "mechanic": 0.70,
    "topic": 0.55,
}


def method():
    paths = [
        Path(m.__file__)
        for m in (
            atomic,
            cards,
            detail_check,
            fidelity,
            grounding,
            short_trial,
            specific,
            decision_screen,
        )
    ]
    return {p.name: file_hash(p) for p in [*paths, Path(__file__)]}


def read_screened(ledger, row):
    if row["cohort"] != "candidate":
        raise ValueError("Calibration or earlier trial material")
    source = resolve(row)
    passage = source["passage"]
    item = Item(row["item"], passage)
    item.public_safe()
    result = decision_screen.screen(ledger, None, "replay", passage)
    scores = result["probabilities"]
    if not scores or (
        result["request"],
        result["receipt"],
        result["tokens"],
        scheduling(result),
        scores["useful"],
        scores["noise"],
    ) != (
        row["request"],
        row["response"],
        row["tokens"],
        row["route"],
        row["useful"],
        row["noise"],
    ):
        raise ValueError("Missing or inconsistent first pass")
    return item


def gate(scores):
    if not scores:
        return "no-scores"
    for field, minimum in MINIMUM.items():
        value = scores.get(field)
        if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= 1:
            return "no-scores"
        if value < minimum:
            return "low-" + field
    return "review"


def assess(ledger, client, cache, item):
    row = specific.draft(cache, item)
    if "proposal" not in row:
        return {**row, "outcome": row["draft"]}
    card = Card.model_validate(row["proposal"])
    if card.mode == "played" and not FIRST_PERSON.search(item.passage):
        return {**row, "outcome": "missing-actor"}
    if not 2 <= len(card.mechanic.split()) <= 6 or len(card.statement.split()) > 33:
        return {**row, "outcome": "shape"}
    evidence = short_trial.screen_card(ledger, client, item, card)
    row["independent"] = evidence
    scores = evidence["scores"]
    status = gate(scores)
    if status != "review":
        return {**row, "outcome": status}
    verdict = atomic.critique(cache, item, card)
    row.update(final_request=verdict["request"], outcome=verdict["verdict"])
    if verdict["verdict"] == "ok":
        keep = all(scores.get(field, 0) >= 0.9 for field in ("condition", "response"))
        checked = specific.trim(card, scores, dict(condition=keep, response=keep))
        if not checked.condition or not checked.response:
            checked = checked.model_copy(update=dict(condition=None, response=None))
        checked.check(item)
        row.update(checked=checked.model_dump(), outcome="supported")
    return row
