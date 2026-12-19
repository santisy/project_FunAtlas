"""A selected pair of puzzles where the original and old witness both keep their results."""

from __future__ import annotations

import itertools
import json

from ..memory.verify import reset
from ..probes.observed import games
from ..secondary import digest, file_hash, require
from ..timing.capture import PIN
from .export import DEMOS
from .reduce import create
from .study import HERE, OUTPUT
from .verify import Invalid, Record, establish, verify

PLAN = "29b0b29dfab60a34097051c60c58d7142893cf0fa10fcf827fd3edab9d2a265d"
TARGET = OUTPUT.with_name("proof-switch.json")
FIRST, OLD, NEW = "33414", "33124", "33412"
BUTTONS = "1234"
RULES = ("neighbors", "spoon")


def positions(path):
    return tuple("slot" + v for v in path)


def paths():
    later = {FIRST[:3] + "".join(tail) for tail in itertools.product(BUTTONS, repeat=2)}
    one = {FIRST[:i] + b + FIRST[i + 1 :] for i in range(5) for b in BUTTONS}
    return sorted(later | one | {OLD})


def check_results(row, truth):
    header = row["header"]
    require(header["build"] == PIN, "Unexpected build")
    records = {}
    for path, sample in zip(paths(), row["plays"], strict=True):
        actual = positions(path)
        walk = truth[actual]
        require(
            sample
            == dict(
                path=list(actual),
                menus=[list(m) for m in walk.menus],
                end="Two happy cats!" if walk.won else "Order incomplete",
            ),
            "Incorrect browser observation",
        )
        records[actual] = Record(actual, walk.menus, walk.won, digest([header, sample]))
    verify_loss = not records[positions(FIRST)].won
    old_win = records[positions(OLD)].won
    main = header["mechanic"] == "neighbors"
    require(
        verify_loss and old_win and records[positions(NEW)].won != main, "Wrong selected comparison"
    )

    proofs = {}
    for priority, claim in (("latest", 3), ("fewest", 2)):
        try:
            establish(positions(FIRST), positions(OLD), priority, claim, records.values())
            valid = True
        except Invalid:
            valid = False
        require(valid == main, "Wrong conclusion under changed rules")
        # A new scope and receipt accompany every freshly observed condition.
        proof = create(
            reset(header),
            digest(["version-contrast", PLAN, header]),
            1,
            digest(row),
            positions(FIRST),
            positions(OLD if main else NEW),
            priority,
            records,
        )
        require(
            proof["value"] == (claim if main else 5 if priority == "latest" else 1),
            "Unverified change",
        )
        proofs[priority] = proof
    return proofs


def compute(data, source):
    require(file_hash(HERE / "switch.md") == data["plan"] == PLAN, "Changed selection")
    for study in source["studies"].values():
        choices = study["games"]["neighbors"]["rows"]
        require(
            min(x[:2] for x in choices if x[-1] == "better_alternative") == [FIRST, OLD],
            "Selection changed",
        )
    known = games()
    results = {}
    for rule, entry in zip(RULES, data["variants"], strict=True):
        require(entry["header"]["mechanic"] == rule, "Wrong condition")
        results[rule] = check_results(entry, known[rule])
    return results


def validate(load):
    record = load("proof-switch")
    proofs = compute(record, load("proof-audit"))
    for key, variants in proofs.items():
        for goal, proof in variants.items():
            archived = json.loads((DEMOS / f"{key}-{goal}.json").read_bytes())
            require(digest(proof) == verify(archived), "Certificate drift")
    return sum(len(r["plays"]) for r in record["variants"])
