"""Run all three strategies on the very same parsed maker brief and pinned retrieval."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256

from funatlas.config import Settings
from funatlas.flash import Flash
from funatlas.studio import controlled_design
from funatlas.studio import design_dialogue as dialog
from funatlas.studio.design_evidence import validate_pins
from funatlas.studio.engine import Request, _calculate
from funatlas.studio.service import open_library
from funatlas.studio.source_review import interpret
from scripts.studio.first_turn.protocol import TASK

from .compare_accounts import INVALID
from .editions import HERE, write_or_verify
from .holdout import PRIVATE, REPORT, RUN, sample, validate
from .meter import StudyMeter, Tape, read
from .panels import DESIGN, mask, visible
from .propose import same


def request(row):
    return Request(brief=row["brief"], question=row["question"] + TASK, genre=row["genre"])


def context(tape, lib, req):
    validate_pins(lib.pack, [], None, None, req.genre)
    plan, retained = interpret(tape, [], req, [], lib.pack)
    pool = dialog.research(lib, req, plan, retained, 1)
    calculation = _calculate(plan)
    if calculation and plan.draw:
        stated = dialog.designer_lines([], 1, req.brief, req.question, req.observation)
        if not dialog.mentions(list(plan.draw.values()), stated):
            calculation = None
    data = dialog.writer_input(req, [], plan.intent, retained, pool.scope, calculation)
    dialog.offer(lib.pack, pool.candidates(lib), data)
    return data


def one(row, lib, seed, live):
    key = row["id"]
    path = RUN / "rules" / key
    tap = Tape(path / "plan", "rules", live)
    req = request(row)
    try:
        data = context(tap, lib, req)
    except RuntimeError as err:
        if str(err) not in INVALID:
            raise
        data = None
    tap.complete()
    if data is None:
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
    same(path / "context.json", data, live)
    order = sorted(DESIGN, key=lambda a: sha256(f"{seed}/{key}/{a}".encode()).digest())
    outputs = {}
    for arm in order:
        writer = Tape(path / arm, "rules-" + arm, live)
        result = {"status": "unrouted"}
        if data and data["intent"] == "design" and not data["scope"].get("conflict"):
            data_arm = data if arm != "empty" else {**data, "evidence": []}
            operation = controlled_design.propose if arm == "controlled" else dialog.write_decision
            try:
                draft = operation(writer, [], data_arm)
                result = draft.model_dump(mode="json")
            except RuntimeError as err:
                if str(err) not in INVALID:
                    raise
                result = {"status": "invalid"}
        writer.complete()
        outputs[arm] = result
    same(path / "answers.json", outputs, live)
    print(key, "complete")


def run(live):
    lock = validate()
    with open_library(Settings(), expanded=True) as lib:
        if lib.pack.revision != read(HERE / "registration.json")["edition"]:
            raise ValueError("Design requires the frozen parent")
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(one, r, lib, lock["seed"], live) for r in sample("rules")]
            for future in futures:
                future.result()


def packet(record=False):
    """Run only once all outputs exist. No criterion can enter generation."""
    answers = {r["id"]: read(RUN / "rules" / r["id"] / "answers.json") for r in sample("rules")}
    cases = {}
    for row in sample("rules", evaluation=True):
        key = row["id"]
        cases[key] = {
            "request": request(row).model_dump(exclude_defaults=True),
            "criterion": row["criterion"],
            "answers": {arm: visible(answers[key][arm]) for arm in DESIGN},
        }
    mask(REPORT, cases, DESIGN, "design", record)
    write_or_verify(REPORT / "rules.tsv", (PRIVATE / "rules.tsv").read_bytes(), record)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--live", action="store_true")
    args = cli.parse_args()
    run(StudyMeter(Flash()) if args.live else None)
    packet(args.live)
