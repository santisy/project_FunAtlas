"""Seal the selected method before opening the authors' files. Network is opt-in."""

import argparse
import csv
import io
from itertools import product
from pathlib import Path

from funatlas.encoder_assets import MODEL_REV
from funatlas.studio import advisor, indexing, snapshot
from funatlas.studio.billing import FINGERPRINT, SCALE
from funatlas.studio.engine import Request
from research.evidence_loop.meter import exclusive

from . import confirmation, sessions
from .bench import HERE, ROOT, read
from .panels import score
from .prompt_seal import ORDER, digest

POLICY = advisor.Policy(accounts="staged", design="contract")
SEAL = HERE / "confirmation-lock.json"
PROTOCOL = "fabc19eb3a9aeb7f9003dc791a42c568ebf3ec924161eb00dfff19fd3a50a4ad"
AUTHORS = {
    "north": "5b15d819c687392058337d930392f92ccbda2ca043f68bf9b84b2912e1c4ca37",
    "south": "0c3870cbb987e2a3b4d4b5d7eb4e350263d2ddf003e1a2f68ecb8d4a8921b8c6",
}
FIELDS = ["genre", "kind", "question", "brief", "followup", "observation", "criterion"]
KINDS = ("event", "opinion", "design")
BASE = Path("src/funatlas/studio")
EDITION = "a3d97f68c7970d729766839579c4c0deb300b8c4f3b6e023386e3882105972ea"
DRIVERS = ("confirm_hosted", "meter", "panels", "sessions", "vectors", "prompt_seal")
# The server receives POLICY as an explicit argument. Installation defaults are out of scope.
CORE = [
    "account_answer",
    "account_reader",
    "advisor",
    "arithmetic",
    "billing",
    "channel_search",
    "choice_table",
    "consultation",
    "continuity",
    "design_context",
    "design_dialogue",
    "design_evidence",
    "design_mcp",
    "design_model",
    "discovery",
    "engine",
    "examples",
    "gateway",
    "indexing",
    "mechanism_pages",
    "release",
    "replay_guard",
    "replay_limits",
    "replay_timing",
    "retrieval",
    "revision_types",
    "rule_writer",
    "service",
    "source_answer",
    "source_review",
    "statement_search",
]


def author_file(region):
    return ROOT / "hosted" / region / "cases.tsv"


def signature():
    confirmation.verify()
    if digest((HERE / "blind-plan.md").read_bytes()) != PROTOCOL:
        raise ValueError("Protocol changed")
    if {a: digest(author_file(a).read_bytes()) for a in AUTHORS} != AUTHORS:
        raise ValueError("Author digest mismatch")
    pack = snapshot.load().pack
    if indexing.edition_id(pack, MODEL_REV) != EDITION:
        raise ValueError("Edition changed")
    return dict(
        authors=AUTHORS,
        protocol=PROTOCOL,
        policy=POLICY.model_dump(),
        edition=EDITION,
        snapshot=pack.revision,
        encoder=MODEL_REV,
        flash=FINGERPRINT,
        source={k: digest((BASE / (k + ".py")).read_bytes()) for k in CORE},
        drivers={k: digest((HERE / (k + ".py")).read_bytes()) for k in DRIVERS},
    )


def tasks():
    if signature() != read(SEAL):
        raise ValueError("Registered code, inputs or deployment changed")
    result = {}
    for region, expected in AUTHORS.items():
        data = author_file(region).read_bytes()
        if digest(data) != expected:
            raise ValueError("Changed author file")
        table = csv.DictReader(io.StringIO(data.decode("utf8")), delimiter="\t", strict=True)
        rows = list(table)
        if table.fieldnames != FIELDS or [(r["genre"], r["kind"]) for r in rows] != list(
            product(ORDER, KINDS)
        ):
            raise ValueError(f"Invalid file or case order in {region}")
        for i, row in enumerate(rows, 1):
            if None in row or not row["criterion"].strip() or not row["question"].strip():
                raise ValueError("Missing input")
            if row["kind"] == "design":
                if not all(row[k].strip() for k in ("brief", "followup")):
                    raise ValueError("Missing design field")
            elif any(row[k] for k in ("brief", "followup", "observation")):
                raise ValueError("Extra account field")
            for request in sessions.requests(row):
                if "criterion" in request:
                    raise ValueError("An evaluation field leaked into the request")
                Request.model_validate({k: v for k, v in request.items() if k != "new_project"})
            result[f"{region[0]}{i:02}"] = row
    if len({r["question"].strip().casefold() for r in result.values()}) != len(result):
        raise ValueError("Duplicate question")
    return result


def panels(name, items, *, scoring=False):
    results = read(ROOT / name / "results.json")
    if set(results) != set(items) or any(
        len(t["turns"]) != len(sessions.requests(items[q])) or t["edition"] != EDITION
        for q, arms in results.items()
        for t in arms.values()
    ):
        raise ValueError("Unexpected number of items, turns or edition")
    for group in ("source", "design", "followup"):
        keep = {
            q: row for q, row in items.items() if (row["kind"] == "design") == (group != "source")
        }
        if not keep:
            continue
        folder = ROOT / (name + "-" + group)
        if scoring:
            score(folder, group)
        else:
            sessions.panel(folder, results, keep, group, int(group == "followup"))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=("lock", "verify", "run", "panel", "score"))
    ap.add_argument("--hosted", action="store_true")
    args = ap.parse_args()
    if args.command == "lock":
        exclusive(SEAL, signature())
        print("Sealed", digest(SEAL.read_bytes()))
    else:
        items = tasks()
        print("Validated", len(items), "independent cases", flush=True)
        if args.command == "run":
            sessions.compare(items, "confirm", POLICY, args.hosted, ceiling=4 * SCALE)
        elif args.command in ("panel", "score"):
            panels("confirm", items, scoring=args.command == "score")
