"""Bind the exploratory writer trial to the original inputs and both actual first drafts."""

import secrets
from hashlib import sha256
from pathlib import Path

from funatlas.flash import MODEL, request_digest
from funatlas.studio import deliberate
from funatlas.studio.billing import FINGERPRINT, SCALE
from funatlas.studio.engine import encode

from ..first_turn import protocol as first
from ..first_turn import run as old
from ..first_turn.release import RESULT
from ..host import digest, verify

ROOT = Path("eval/v04/deliberate")
STUDY = Path("scripts/studio/deliberate")
CAP = 4 * SCALE
ARMS = ("original_offered", "candidate_offered", "original_empty", "candidate_empty")


def baseline(pack):
    """No new planner calls, searches, summaries or substitutions in either window."""
    root = first.ROOT
    locked, jobs = first.verified(root)
    verify(pack.revision == locked["dataset"], "Unexpected pack")
    tape = old.Tape(root, locked)
    prior = first.read(root / "contexts.json")
    manifest, inputs = old.plans(pack, tape, jobs, locked, previous=prior)
    verify(prior == manifest and len(inputs) == 24, "Missing original context")
    states, panels = old.answers(tape, jobs, inputs)
    sealed = {
        "contexts": digest(manifest),
        "calls": digest(tape.calls),
        "states": states,
        "panels_sha256": digest(panels),
    }
    original = first.read(root / "report.json")
    verify(
        sealed == first.read(root / "sealed.json")
        and original["sealed"] == digest(sealed)
        and digest(original) == RESULT,
        "Original writer sample changed",
    )
    records = {}
    for job in jobs:
        index = str(job["index"])
        row = panels["cases"][job["label"]]
        data = inputs[index]
        records[index] = {
            "request": row["request"],
            "criterion": row["criterion"],
            "answers": {
                arm: row["answers"][k]
                for k, arm in job["answers"].items()
                if arm.startswith("original_")
            },
            "offered": data,
            "empty": {**data, "evidence": []},
        }
    return records, tape.calls, states


def order(seed):
    jobs = first.order(seed)
    for job in jobs:
        job["label"] = "Q" + job["label"][1:]
        job["answers"] = {
            k: arm.replace("checked_", "candidate_") for k, arm in job["answers"].items()
        }
    return jobs


def registration(records, seed, when):
    files = (
        Path("src/funatlas/studio/deliberate.py"),
        Path("docs/v04/deliberate-plan.md"),
        STUDY / "protocol.py",
        STUDY / "run.py",
        STUDY / "report.py",
    )
    lengths = []
    inputs = {}
    for index, row in records.items():
        for source in first.CONDITIONS:
            text = encode(row[source])
            initial, retry = [deliberate.request(text, retry=flag) for flag in (False, True)]
            lengths.append(sum(len(m["content"]) for m in retry["messages"]))
            inputs[f"{index}/{source}"] = {
                "user": sha256(text.encode()).hexdigest(),
                "initial": request_digest(initial),
                "retry": request_digest(retry),
            }
    return {
        "protocol": "funatlas-deliberate-1",
        "exploratory_reuse": True,
        "utc": when,
        "first_turn_result": RESULT,
        "model": MODEL,
        "fingerprint": FINGERPRINT,
        "peak_units": CAP,
        "output_limit": deliberate.LIMIT,
        "max_retry_chars": max(lengths),
        "files": {str(path): sha256(path.read_bytes()).hexdigest() for path in files},
        "inputs": inputs,
        "seed_commitment": digest(seed),
        "order_commitment": digest(order(seed)),
    }


def seal(root, records):
    seed = secrets.token_hex(32)
    locked = registration(records, seed, first.now())
    root.mkdir(mode=0o700)
    first.write(root / "assignment.json", {"seed": seed, "jobs": order(seed)})
    first.write(root / "registration.json", locked)
    print("Registration", digest(locked), "longest retry", locked["max_retry_chars"])


def verified(root, records):
    assignment = first.read(root / "assignment.json")
    locked = first.read(root / "registration.json")
    seed = assignment["seed"]
    verify(assignment["jobs"] == order(seed), "Arm assignments changed")
    verify(locked == registration(records, seed, locked["utc"]), "Writer registration drift")
    return locked, assignment["jobs"]
