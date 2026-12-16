"""Repeat only the factual writer for the two changed windows. The service stays frozen."""

import argparse
import json
import os
from pathlib import Path

from funatlas.encoder_assets import MODEL_REV
from funatlas.flash import MODEL, Completion, Flash, payload, request_digest
from funatlas.studio.billing import FINGERPRINT, SCALE
from funatlas.studio.design_dialogue import offer, writer_input
from funatlas.studio.design_model import DesignModel
from funatlas.studio.discovery import describe
from funatlas.studio.engine import Advice, Request, encode
from funatlas.studio.indexing import edition_id
from funatlas.studio.source_answer import SOURCE, fact
from scripts.studio.field.allocation import priced_units
from scripts.studio.field.audit import lines, require
from scripts.studio.field.replay import read

from .probe import check, inputs
from .recover import DEST

ROUNDS = 3


class Budget(DesignModel):
    def check_reservation(self, db, now, estimate):
        super().check_reservation(db, now, estimate)
        spent = db.execute(
            "SELECT coalesce(sum(amount),0) FROM requests WHERE stage='trace04-writer'"
        ).fetchone()[0]
        require(spent + estimate <= SCALE // 8, "Follow-up writing budget reached")


def context(pack, row, keys):
    answer = Advice.model_validate(row["response"])
    req = Request(**{k: v for k, v in row["request"].items() if k != "new_project"})
    g = answer.grounding
    require(
        g.intent == "source" and answer.source_review is None and keys, "Use a single source window"
    )
    data = writer_input(req, [], g.intent, answer.context, g.scope, answer.calculation)
    full = describe(pack, edition_id(pack, MODEL_REV), keys).records
    require(offer(pack, full, data) == full, "Changed evidence length")
    return data


def plan():
    old, new, rows = inputs()
    report = read(DEST / "retrieval.json")
    changed = check(old, new, rows, report)["changed"]
    require(changed == ["m01", "m13"], "Unexpected changed windows")
    windows = {}
    for row in rows:
        label = row["id"]
        if label not in changed:
            continue
        original = row["response"]
        before = context(old, row, original["retrieved"])
        previous = [r["input_sha256"] for r in original["receipts"] if r["stage"] == "answer"]
        body = payload(SOURCE, encode(before), output="json_object", limit=1700)
        require(previous == [request_digest(body)], "Different original writer input")
        windows[label, "before"] = before
        windows[label, "after"] = context(new, row, report["after"][label])
    for i in range(ROUNDS):
        for j, label in enumerate(changed):
            for arm in ("after", "before") if (i + j) % 2 else ("before", "after"):
                yield dict(id=label, round=i + 1, arm=arm), windows[label, arm]


def replay_turn(spec, data, call):
    calls = []

    def complete(stage, body):
        result = call(body)
        require(
            stage == "answer"
            and result.model == MODEL
            and result.fingerprint == FINGERPRINT
            and result.input_sha256 == request_digest(body),
            "Changed writing request",
        )
        calls.append(result.model_dump(mode="json"))
        if result.finish != "stop":
            raise RuntimeError("Incomplete response")
        return result

    try:
        result = fact(complete, [], data).model_dump(mode="json")
    except RuntimeError:
        require(calls, "No response returned")
        result = None
    return dict(**spec, calls=calls, answer=result)


def run(output):
    require("FUNATLAS_DAILY_CNY" not in os.environ, "Use the default budget")
    tasks = list(plan())
    with Flash() as client, output.open("x") as log:
        meter = Budget(client)

        def ask(body):
            return meter.measure("trace04-writer", body)

        for spec, data in tasks:
            item = replay_turn(spec, data, ask)
            print(json.dumps(item, separators=(",", ":")), file=log, flush=True)
            print(spec, "saved" if item["answer"] else "failed", flush=True)


def verify(path):
    cost = 0
    changed = {r["note"]["key"] for r in read(DEST / "update.json")["observations"]}
    for (spec, data), row in zip(plan(), lines(path), strict=True):
        calls = [Completion.model_validate(c) for c in row["calls"]]
        cost += sum(priced_units(c)[1] for c in calls)
        cursor = iter(calls)
        result = replay_turn(spec, data, lambda body, cursor=cursor: next(cursor))
        require(result == row and next(cursor, None) is None, "Changed reply or additional call")
        answer = row["answer"] or {}
        print(
            *spec.values(),
            answer.get("status", "failed"),
            [r["key"] for r in answer.get("references", []) if r["key"] in changed],
        )
    print("Estimated CNY", cost / SCALE)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--live",
        action="store_true",
        help="Pay for three paired generations on each changed window",
    )
    cli.add_argument("--log", type=Path, default=DEST / "writer.jsonl")
    args = cli.parse_args()
    if args.live:
        run(args.log)
    verify(args.log)


if __name__ == "__main__":
    main()
