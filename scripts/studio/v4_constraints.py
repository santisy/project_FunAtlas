"""Compare two follow-up writers on identical synthetic histories with no evidence."""

import argparse
import json
import secrets
from collections import Counter
from hashlib import sha256
from pathlib import Path
from statistics import median

from funatlas.flash import MODEL, Completion, Flash, request_digest
from funatlas.studio import design_dialogue as dialog
from funatlas.studio.billing import FINGERPRINT, SCALE, charged, reserved
from funatlas.studio.design_context import designer_lines
from funatlas.studio.design_evidence import Scope
from funatlas.studio.design_model import DesignModel
from funatlas.studio.engine import Prior, Request, generate

from .host import digest, verify
from .v4_dialogue_live import save, validate_writing

CASES = Path("eval/v04/dialogue/constraints/cases.json")
FROZEN = "f27f98b6b0ddb1b3e2ee25eaed63fc53e2b764ea51b51a48e185f5c294282ad8"
CHECKED = "a3d8d36fab60dad5d7688fe2a92833221221826410ccbb8f542122ae7eb11893"
FIRST_WRITER = "eb88048954bc85c164ae000cbccac8012ec3b78b1d4c918270aad2c81b250ef2"
ARMS = ("original", "followup")
SIDES = ("left", "right")
AXES = ("feasible", "explicit_check", "revision", "usable_test")


def cases(batch="first"):
    verify(batch in {"first", "checked"}, "Unknown comparison")
    file = CASES if batch == "first" else CASES.with_name("cases-checked.json")
    raw = file.read_bytes()
    expected = FROZEN if batch == "first" else CHECKED
    verify(sha256(raw).hexdigest() == expected, "Changed feasibility cases")
    return json.loads(raw)


def context(row):
    """Only public game facts, the scripted prior suggestion and latest question enter the call."""
    lines = designer_lines([], 1, row["brief"], "", "")
    prior = Prior(
        question="What should I change?", answer=row["previous"], memory="", context=lines
    )
    scope = Scope(apps=[], channels=[], unresolved=[], excluded_pins=[])
    return dialog.writer_input(
        Request(question=row["followup"]), [prior], "design", lines, scope, None
    )


def decision(call, row, arm, batch="first"):
    data = context(row)
    bills = []
    if arm == "followup" and batch == "checked":
        try:
            result = dialog.write_decision(call, bills, data)
        except RuntimeError:
            if [r.stage for r in bills[-2:]] != ["answer", "answer"]:
                raise
            return None
        receipts = [b.model_dump(mode="json") for b in bills]
        withheld = validate_writing(receipts, data, result)
        return None if withheld else result.model_dump(exclude_none=True)
    prompt = dialog.WRITE
    if arm == "followup":
        prompt = (CASES.parent / "first" / "writer.txt").read_text()
        verify(sha256(prompt.encode()).hexdigest() == FIRST_WRITER, "Changed pilot writer")
    try:
        result = generate(
            call,
            bills,
            "answer",
            prompt,
            data,
            dialog.Decision,
            1700,
            require_questions=True,
            retry_extra=dialog.WRITE_REPAIR,
        )
    except RuntimeError:
        if len(bills) != 2:
            raise
        return None
    return result.model_dump(exclude_none=True)


def run(model, out, batch="first"):
    rows = cases(batch)
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    study = {"batch": batch, "seed": secrets.token_hex(32), "responses": {}}
    spent = 0
    for i, (key, row) in enumerate(rows.items()):
        pair = study["responses"][key] = {}
        for arm in ARMS if i % 2 == 0 else reversed(ARMS):
            samples = pair[arm] = []

            def capture(stage, body, samples=samples):
                nonlocal spent
                verify(spent + reserved(body) <= SCALE, "Feasibility study ceiling reached")
                reply = model(stage, body)
                spent += charged(reply)
                samples.append({"stage": stage, **reply.model_dump(mode="json")})
                save(out / "study.json", study)
                return reply

            decision(capture, row, arm, batch)
    shown = panels(study)
    save(out / "panels.json", shown)
    print("Review panels.json before reading study.json. Panel digest", digest(shown))


def replay(row, arm, samples, batch):
    remaining = [(r.get("stage", "answer"), Completion.model_validate(r)) for r in samples]
    maximum = 8 if batch == "checked" and arm == "followup" else 2
    verify(1 <= len(remaining) <= maximum, "Bad receipt count")

    def recorded(stage, body):
        verify(remaining and stage == remaining[0][0], "Unexpected call")
        _, answer = remaining.pop(0)
        verify(
            answer.input_sha256 == request_digest(body)
            and answer.model == MODEL
            and answer.fingerprint == FINGERPRINT
            and answer.finish == "stop"
            and 0 < charged(answer) <= reserved(body),
            "Changed request or deployment",
        )
        return answer

    result = decision(recorded, row, arm, batch)
    verify(not remaining, "Unused sample")
    return result


def assignment(seed, batch="first"):
    order = sorted(cases(batch), key=lambda label: digest([seed, label]))
    return {label: ARMS if i % 2 else ARMS[::-1] for i, label in enumerate(order)}


def panels(study):
    batch = study.get("batch", "first")
    rows = cases(batch)
    pairs = study["responses"]
    verify(list(rows) == list(pairs), "Missing or reordered case")
    arms = assignment(study["seed"], batch)
    shown = {}
    for i, (label, row) in enumerate(rows.items()):
        pair = pairs[label]
        verify(tuple(pair) == (ARMS if i % 2 == 0 else ARMS[::-1]), "Wrong generation order")
        item = shown[label] = dict(row)
        for side, arm in zip(SIDES, arms[label], strict=True):
            item[side] = replay(row, arm, pair[arm], batch)
    return {"commitment": digest(study["seed"]), "axes": list(AXES), "cases": shown}


def costs(study, arm):
    runs = [
        [Completion.model_validate(r) for r in pair[arm]] for pair in study["responses"].values()
    ]
    calls = [r for turn in runs for r in turn]
    return {
        "calls": len(calls),
        "median_model_ms_per_case": round(median(sum(r.ms for r in turn) for turn in runs), 2),
        "prompt_tokens": sum(r.usage.prompt_tokens for r in calls),
        "cached_tokens": sum(r.usage.prompt_cache_hit_tokens for r in calls),
        "completion_tokens": sum(r.usage.completion_tokens for r in calls),
        "estimated_offpeak_cny": sum(charged(r) for r in calls) / (2 * SCALE),
    }


def score(study, review):
    shown = panels(study)
    verify(review["panels_sha256"] == digest(shown), "Changed panels")
    verify(review["cases"].keys() == shown["cases"].keys(), "Review every case")
    totals = {arm: Counter() for arm in ARMS}
    changes = {key: {"gains": [], "losses": []} for key in AXES}
    for label, order in assignment(study["seed"], study.get("batch", "first")).items():
        case = review["cases"][label]
        verify(set(case) == set(SIDES), "Review each arm")
        values = {}
        for side, arm in zip(SIDES, order, strict=True):
            checks = case[side]["passes"]
            verify(
                len(checks) == len(AXES)
                and all(type(v) is bool for v in checks)
                and case[side]["note"].strip()
                and (shown["cases"][label][side] or not any(checks)),
                "Incomplete review or points awarded to a failed call",
            )
            values[arm] = dict(zip(AXES, checks, strict=True))
            totals[arm].update(values[arm])
        for key in AXES:
            if values["original"][key] != values["followup"][key]:
                direction = "gains" if values["followup"][key] else "losses"
                changes[key][direction].append(label)
    return {
        "pairs": len(shown["cases"]),
        "checks": totals,
        "changes": changes,
        "usage": {arm: costs(study, arm) for arm in ARMS},
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--live", type=Path, help="Meter a fresh set of writer pairs in a new folder")
    mode.add_argument("--check", type=Path, help="Offline replay of study.json and review.json")
    cli.add_argument("--batch", choices=("first", "checked"), default="checked")
    args = cli.parse_args()
    if args.live:
        with Flash() as client:
            run(DesignModel(client), args.live, args.batch)
    else:
        study, review = (
            json.loads((args.check / name).read_bytes()) for name in ("study.json", "review.json")
        )
        print(json.dumps(score(study, review), indent=2))


if __name__ == "__main__":
    main()
