"""Keep missing plans visible when a frozen planner rejects both attempts."""

import argparse
import json
from pathlib import Path

from pydantic import ValidationError

from funatlas.config import Settings
from funatlas.flash import Flash, payload, request_digest
from funatlas.studio import design_dialogue as dialog
from funatlas.studio.design_model import DesignModel
from funatlas.studio.engine import Receipt, Request, encode
from funatlas.studio.reader import no_duplicates
from funatlas.studio.service import open_library

from . import v4_dialogue_retrieval as rank
from .host import verify
from .v4_dialogue_live import save, validate_receipts

ROOT = rank.LOCK.parent
QUESTIONS = ROOT / "collection.tsv"
REGISTRATION = "4594ee8626205af81094536c16be1f9264fa14d481c3efc205661bc64761fd48"
SEAL = "1f63b9be32efa92e18af12d65fd7307647764561576dcd85384faf98bed96a8b"
EDITION = "7190f74e1ec55d91512a2aac0be118fcc06e4b4bcb27f0b33c12431467e594fd"


def read(file):
    return json.loads(file.read_bytes(), object_pairs_hook=no_duplicates)


def registration():
    seal = ROOT / "collection-lock.json"
    verify(rank.digest(seal.read_bytes()) == SEAL, "Question registration drift")
    meta = read(seal)
    verify(
        rank.digest(rank.LOCK.read_bytes()) == meta["retrieval_lock"] == REGISTRATION
        and rank.registration() == read(rank.LOCK),
        "Retrieval registration drift",
    )
    verify(
        QUESTIONS.name == meta["question_file"]
        and rank.digest(QUESTIONS.read_bytes()) == meta["sha256"]
        and rank.digest(Path("scripts/studio/field/questions.py").read_bytes())
        == meta["selector_sha256"],
        "Changed questions or selector",
    )
    return meta


def brief(case):
    return Request(question=case["question"], brief=case["history"])


def planner_key(request):
    data, _ = dialog.planner_input(request, [])
    return request_digest(payload(dialog.PLAN, encode(data), output="json_object", limit=650))


def receipt(stage, reply):
    return Receipt(
        stage=stage,
        model=reply.model,
        fingerprint=reply.fingerprint,
        input_sha256=reply.input_sha256,
        prompt_tokens=reply.usage.prompt_tokens,
        completion_tokens=reply.usage.completion_tokens,
        cache_hits=reply.usage.prompt_cache_hit_tokens,
        ms=reply.ms,
    ).model_dump()


def rejection(text, context):
    """Report the failed condition without retaining an invalid output or model internals."""
    try:
        value = json.loads(text, object_pairs_hook=no_duplicates)
        dialog.ResearchPlan.model_validate(value, context=context)
    except ValidationError as error:
        return [
            {"path": list(e["loc"]), "type": e["type"]}
            for e in error.errors(include_input=False, include_context=False, include_url=False)
        ]
    except (ValueError, TypeError, RecursionError) as error:
        return [{"path": [], "type": type(error).__name__}]
    raise ValueError("A rejected plan appears valid")


def collect(model, path):
    """Only request new plans. An invalid attempt is terminal for this case."""
    registration()
    records = read(path) if path.exists() else {}
    for case in rank.load_cases(QUESTIONS, True):
        request = brief(case)
        key = planner_key(request)
        if key in records:
            continue
        replies = []

        def track(stage, body, replies=replies):
            response = model(stage, body)
            replies.append(response)
            return response

        try:
            rank.prepare(request, records, track)
        except RuntimeError:
            if len(replies) != 2:
                raise
            data, _ = dialog.planner_input(request, [])
            records[key] = {
                "plan": None,
                "receipts": [receipt("understand", r) for r in replies],
                "invalid": [rejection(r.content, data) for r in replies],
            }
        save(path, records)
        print(case["id"], "planned" if records[key]["plan"] else "rejected", flush=True)


def checked_plan(request, records):
    key = planner_key(request)
    entry = records[key]
    if entry["plan"] is not None:
        return rank.prepare(request, records, None)
    data, _ = dialog.planner_input(request, [])
    validate_receipts(entry["receipts"], "understand", data)
    verify(
        len(entry["receipts"]) == 2 and len(entry["invalid"]) == 2 and all(entry["invalid"]),
        "Incomplete failed planner record",
    )
    return key, None


def measure(lib, records):
    """Use the registered comparison and account for an unavailable plan as a miss."""
    meta = registration()
    verify(
        lib.edition == EDITION
        and lib.pack.revision == meta["dataset"]
        and lib.encoder is not None
        and lib.reviews is None,
        "Use the original expanded vector edition",
    )
    rows = []
    for case in rank.load_cases(QUESTIONS, True):
        request = brief(case)
        key, plan = checked_plan(request, records)
        methods, scope = rank.compare(lib, request, plan.searches if plan else [], plan)
        if plan is None:
            methods.update(without_genre_balance=[], scoped=[])
        rows.append(
            {
                "track": "holdout",
                "id": case["id"],
                "target": case["key"],
                "planner": key,
                "scope": scope.model_dump() if scope else None,
                "rankings": methods,
            }
        )
    verify(len({r["planner"] for r in rows}) == len(records) == len(rows), "Unmatched plan")
    return {
        "edition": lib.edition,
        "sources": {"holdout": meta["sha256"]},
        "summary": rank.summarize(lib.pack, rows),
        "scope": rank.boundaries(lib.pack, [r for r in rows if r["scope"]]),
        "broad": rank.broad_coverage(lib),
        "rows": rows,
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--cache", type=Path, required=True)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--live", action="store_true", help="Meter missing planner inputs once")
    mode.add_argument("--out", type=Path, help="Rerank cached plans without paid calls")
    args = cli.parse_args()
    if args.live:
        with Flash() as client:
            collect(DesignModel(client), args.cache)
    else:
        with open_library(Settings(), expanded=True) as lib:
            result = measure(lib, read(args.cache))
        with args.out.open("x") as file:
            json.dump(result, file, separators=(",", ":"))
            file.write("\n")


if __name__ == "__main__":
    main()
