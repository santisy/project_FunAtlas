"""Turn an authenticated Decision receipt into a scheduling choice, never a truth label."""

import json
from pathlib import Path

from research.label_recovery.panel import same_or_new
from scripts.studio.field import decision_screen as model

from .decision_pass import verify_policy
from .filter_draw import PUBLIC
from .queue import file_hash
from .receipts import canonical, digest
from .restore import FOLDER

NOISE = 0.55
USEFUL = 0.06
AUDIT_TENTHS = 1


def register():
    verify_policy()
    seal = {
        "screen": file_hash(PUBLIC / "policy.json"),
        "plan": file_hash(FOLDER / "confirm-plan.md"),
        "rule": file_hash(Path(__file__)),
        "audit_tenths": AUDIT_TENTHS,
        "noise_min": NOISE,
        "useful_max": USEFUL,
    }
    same_or_new(PUBLIC / "thresholds.json", canonical(seal) + b"\n")


def scheduling(decision, *, audit=True):
    values = decision["probabilities"]
    if not values or decision["action"] in {"blocked", "invalid"}:
        return "hold"
    if values["noise"] >= NOISE and values["useful"] <= USEFUL:
        if (
            audit
            and int(digest(("low-tail/1/" + decision["request"]).encode()), 16) % 10 < AUDIT_TENTHS
        ):
            return "audit"
        return "defer"
    if values["useful"] >= 0.5:
        return "prioritize"
    return "retain"


def verified(ledger, row, decision):
    if (
        row["key"] != decision["key"]
        or {"key": row["key"], **model.screen(ledger, None, "replay", row["passage"])} != decision
    ):
        raise ValueError("Decision or passage changed")
    return scheduling(decision)


def passed(confirmation):
    seal = json.loads((PUBLIC / "thresholds.json").read_bytes())
    if seal["rule"] != file_hash(Path(__file__)):
        raise ValueError("Routing policy changed")
    return (
        confirmation["input"] == 1080
        and confirmation["hold"] == 0
        and confirmation["useful"] > 0
        and confirmation["defer"] > 0
        and 100 * confirmation["misses"] <= confirmation["useful"]
        and 10 * confirmation["noise_deferred"] >= 9 * confirmation["defer"]
    )
