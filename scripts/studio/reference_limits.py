"""Replay a factual writer with the exact selected windows from the single-game study."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

from funatlas.flash import Flash
from funatlas.studio.design_model import DesignModel
from funatlas.studio.discovery import cite
from funatlas.studio.engine import Request
from funatlas.studio.fieldwork import expanded_pack
from funatlas.studio.source_limits import limited_fact

from .field.audit import lines, require
from .host import digest
from .isolation import ROOT
from .recorded_calls import Tape
from .reference_check import DEST, write
from .reference_questions import questions
from .reference_recovery import assessment
from .reference_release import judgments, writer_charges
from .v4_dialogue_live import usage, verify_turn

LOG = DEST / "limits.jsonl"
SCORE = DEST / "limits.json"


def cases(pack):
    for row in lines(DEST / "roles.jsonl"):
        reply, context = verify_turn(
            pack, Request(**row["request"]), [], row["response"], source_policy="same_game"
        )
        if reply.grounding.intent == "source" and reply.retrieved:
            yield row, context


def record(pack, path):
    with path.open("x") as out, Flash() as api:
        tape = Tape("limits04", DesignModel(api))
        for source, context in cases(pack):
            row = dict(id=source["id"], calls=[])
            try:
                result, _ = tape.exercise(limited_fact, context, row["calls"])
                print(row["id"], result.status if result else "invalid", flush=True)
            finally:
                print(json.dumps(row, separators=(",", ":")), file=out, flush=True)


def binding():
    return {
        f: sha256((ROOT / f).read_bytes()).hexdigest()
        for f in (
            "docs/v04/limits-plan.md",
            "src/funatlas/studio/source_limits.py",
            "scripts/studio/recorded_calls.py",
            "eval/v04/reference/roles.jsonl",
            "eval/v04/reference/negative.tsv",
        )
    }


def compare(pack, records):
    expected = {r["id"]: r["key"] for r in questions(pack)}
    tape = Tape("limits04")
    controls, results, payments = [], [], []
    for (source, context), recorded in zip(cases(pack), records, strict=True):
        key = source["id"]
        require(
            set(recorded) == {"calls", "id"} and recorded["id"] == key,
            "Changed writer case",
        )
        draft, _ = tape.exercise(limited_fact, context, recorded["calls"])
        payments.extend(writer_charges(recorded["calls"]))
        original = source["response"]
        selected = [ref.key for ref in draft.references] if draft else []
        before = [ref["key"] for ref in original["references"]]
        result = dict(id=key, previous=original["status"], now=draft.status if draft else "failed")
        if key in expected:
            result.update(
                original=expected[key] in before,
                limited=expected[key] in selected,
                original_explanation=expected[key] in before
                and result["previous"] == "explanation",
                limited_explanation=expected[key] in selected and result["now"] == "explanation",
            )
        else:
            control = dict(
                answer=draft.answer if draft else None,
                sources=[cite(pack, k).model_dump(mode="json") for k in selected],
            )
            controls.append(dict(id=key, request=source["request"], response=control))
        results.append(result)
    require(len(results) == 51 and len(controls) == 18, "Missing fixed-window test")
    counts = {
        k: sum(row.get(k, False) for row in results)
        for k in ("original", "limited", "original_explanation", "limited_explanation")
    }
    return dict(
        protocol=binding(),
        dataset=pack.revision,
        log=digest(records),
        costs=usage(payments),
        counts=counts,
        failed=sum(row["now"] == "failed" for row in results),
        results=results,
    ), assessment(controls, versions=True)


def evaluate(pack):
    score, panels = compare(pack, list(lines(LOG)))
    review = judgments(panels, DEST / "limit-judgments.tsv")
    c = score["counts"]
    return dict(
        **score,
        review=review,
        eligible=(
            not score["failed"]
            and c["limited"] >= c["original"]
            and c["limited_explanation"] >= c["original_explanation"]
            and not review["overclaim"]
            and review["addresses_gap"] == 18
            and review["narrow_supported"] >= 16
        ),
    )


def verify(pack):
    study = evaluate(pack)
    require(study == json.loads(SCORE.read_bytes()), "Changed writer comparison")
    return study


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--live", type=Path, help="Make new hosted calls at an unused log path")
    mode.add_argument("--assess", nargs=2, type=Path, metavar=("LOG", "OUT"))
    mode.add_argument("--write", action="store_true", help="Create the public assessment once")
    args = parser.parse_args()
    pack = expanded_pack()
    if args.live:
        record(pack, args.live)
        return
    if args.assess:
        log, path = args.assess
        study, panels = compare(pack, list(lines(log)))
        write(path, panels)
    elif args.write:
        study = evaluate(pack)
        write(SCORE, study)
    else:
        study = verify(pack)
    print({k: v for k, v in study.items() if k not in ("results", "protocol")})


if __name__ == "__main__":
    main()
