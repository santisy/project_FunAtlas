"""Prospective paired validation with fixed writers and separately authored maker questions."""

import secrets
from collections import Counter
from hashlib import sha256
from itertools import combinations, permutations
from pathlib import Path

from funatlas.flash import MODEL, payload, request_digest
from funatlas.studio import deliberate
from funatlas.studio import design_dialogue as dialog
from funatlas.studio.billing import FINGERPRINT, SCALE
from funatlas.studio.engine import RETRY, RETRY_RECORD, Request, encode

from ..deliberate.protocol import ARMS
from ..first_turn import protocol as first
from ..host import digest, verify

ROOT = Path("eval/v04/validation-writer")
SCRIPTS = Path("scripts/studio/validation_writer")
SHEET = "e97dceb7947972ef8bb1011cc0165abc0895019b57ea9a23ea506a9a55a23e32"
WRITER = "936d79c80146879651015ed3cd25b3dfe1a7fcb7c4c74b333ff96bdc18060c6d"
CAP = 4 * SCALE


def request(item):
    # The question is complete as written. No assessment key or earlier study suffix.
    return Request(**{key: item[key] for key in ("brief", "question", "genre", "observation")})


def fixtures(path):
    verify(sha256(path.read_bytes()).hexdigest() == SHEET, "Independent maker sheet changed")
    cases = first.read(path)
    verify(
        len(cases) == len({item["id"] for item in cases}) == 12
        and Counter(item["genre"] for item in cases) == Counter({name: 2 for name in first.GENRES})
        and len({digest(request(item).model_dump()) for item in cases}) == 12,
        "Invalid independent questions",
    )
    return cases


def order(seed):
    def shuffled(domain, items):
        return sorted(items, key=lambda item: digest([seed, domain, item]))

    def balanced(domain):
        # Half of S4, chosen by parity. Every position and ordered adjacent pair
        # is balanced, and no panel repeats an allocation.
        parity = int(digest([seed, domain]), 16) % 2
        rows = [
            list(row)
            for row in permutations(ARMS)
            if sum(left > right for left, right in combinations(row, 2)) % 2 == parity
        ]
        return shuffled(domain + "-rows", rows)

    make, show = balanced("write"), balanced("display")
    labels = shuffled("labels", range(1, 13))
    return [
        {
            "index": i,
            "label": f"R{labels[i]:02}",
            "generation": make[i],
            "answers": dict(zip("ABCD", show[i], strict=True)),
        }
        for i in shuffled("cases", range(12))
    ]


def window(data, arm):
    return data if arm.endswith("_offered") else {**data, "evidence": []}


def writer_hashes(data):
    hashes = {}
    for arm in ARMS:
        text = encode(window(data, arm))
        if arm.startswith("candidate_"):
            calls = [deliberate.request(text, retry=flag) for flag in (False, True)]
        else:
            calls = [
                payload(prompt, text, output="json_object", limit=1700)
                for prompt in (
                    dialog.WRITE,
                    dialog.WRITE + RETRY + RETRY_RECORD + dialog.WRITE_REPAIR,
                )
            ]
        hashes[arm] = [request_digest(call) for call in calls]
    return hashes


def registration(cases, seed, when):
    baseline, _ = first.verified(first.ROOT)
    files = [
        Path("src/funatlas/studio/deliberate.py"),
        Path("docs/v04/validation-writer-plan.md"),
        SCRIPTS / "protocol.py",
        SCRIPTS / "run.py",
        SCRIPTS / "report.py",
        Path("scripts/studio/deliberate/report.py"),
        Path("scripts/studio/deliberate/protocol.py"),
    ]
    hashes = {str(file): sha256(file.read_bytes()).hexdigest() for file in files}
    verify(hashes[str(files[0])] == WRITER, "Candidate writer changed before validation")
    return {
        "protocol": "funatlas-validation-writer-1",
        "utc": when,
        "model": MODEL,
        "fingerprint": FINGERPRINT,
        "dataset": baseline["dataset"],
        "edition": first.EDITION,
        "original_protocol": digest(baseline),
        "independent_sheet": SHEET,
        "peak_units": CAP,
        "files": hashes,
        "requests": digest([request(case).model_dump() for case in cases]),
        "seed_commitment": digest(seed),
        "order_commitment": digest(order(seed)),
    }


def seal(root, path):
    cases = fixtures(path)
    seed = secrets.token_hex(32)
    locked = registration(cases, seed, first.now())
    root.mkdir(mode=0o700)
    (root / "cases.json").write_bytes(path.read_bytes())
    first.write(root / "assignment.json", {"seed": seed, "jobs": order(seed)})
    first.write(root / "registration.json", locked)
    print("Registration", digest(locked))


def verified(root):
    cases = fixtures(root / "cases.json")
    locked = first.read(root / "registration.json")
    assignment = first.read(root / "assignment.json")
    seed = assignment["seed"]
    verify(assignment["jobs"] == order(seed), "Changed assignment")
    verify(locked == registration(cases, seed, locked["utc"]), "Changed validation protocol")
    return locked, cases, assignment["jobs"]
