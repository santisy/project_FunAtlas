"""Compare responses to maker corrections with controls and identical evidence windows."""

import argparse
import json
import secrets
from collections import Counter
from hashlib import sha256
from pathlib import Path

from funatlas.flash import Flash
from funatlas.studio import design_dialogue as dialog
from funatlas.studio import followups
from funatlas.studio.billing import SCALE
from funatlas.studio.continuity import remember, restore
from funatlas.studio.design_model import DesignModel
from funatlas.studio.discovery import describe
from funatlas.studio.engine import Request
from funatlas.studio.fieldwork import expanded_pack

from .field.audit import lines, require, tsv
from .host import digest
from .isolation import ROOT
from .recorded_calls import Tape
from .reference_check import DEST, write
from .reference_release import writer_charges
from .v4_constraints import cases, context
from .v4_dialogue_live import usage, verify_turn

ARMS = {"fixed": dialog.write_decision, "choice": followups.write}
CHECKS = {
    2: "Reconsider the forecast. No draft deltas or giving away the winning choice. Compare an allowed change. Preserve fixed displays and distinguish prediction from following the larger number.",
    3: "Respond to the Sprint or wind change as a hypothesis. Do not fix the observed loss in both arms by assumption. Preserve two breeze schedules and the short interface. Test for a draft or opening choice that becomes irrelevant.",
}
LOG = DEST / "decisions.jsonl"
REVIEW = DEST / "decisions.tsv"
SCORE = DEST / "decisions.json"


def binding():
    names = (
        "docs/v04/followups-plan.md",
        "src/funatlas/studio/followups.py",
        "src/funatlas/studio/continuity.py",
        "scripts/studio/recorded_calls.py",
        "eval/v04/reference/editable.json",
        "eval/v04/reference/rolecheck.jsonl",
    )
    return {f: sha256((ROOT / f).read_bytes()).hexdigest() for f in names}


def maker(pack):
    history = []
    for row in lines(DEST / "rolecheck.jsonl"):
        if row["label"] != "maker":
            continue
        request = Request(**row["request"])
        result, _ = verify_turn(pack, request, history, row["response"], source_policy="same_game")
        g = result.grounding
        if history:
            data = dialog.writer_input(
                request, history, g.intent, result.context, g.scope, result.calculation
            )
            restore(data, request, history)
            notes = describe(pack, result.edition, result.retrieved).records
            dialog.offer(pack, notes, data)
            yield f"maker-{result.turn}", "maker", data, CHECKS[result.turn]
        history.append(remember(request, result))


def tasks(pack):
    fixed = cases("checked")
    editable = json.loads((DEST / "editable.json").read_bytes())
    require(
        len(fixed) == 12 and len(editable) == 8 and not fixed.keys() & editable.keys(),
        "Wrong question count",
    )
    for group, rows in (("fixed", fixed), ("editable", editable)):
        for key, row in rows.items():
            require(set(row) == {"brief", "previous", "followup", "check"}, "Unknown condition")
            yield key, group, context(row), row["check"]
    yield from maker(pack)


def order(i):
    return list(ARMS)[:: 1 if i % 2 == 0 else -1]


def record(pack, path):
    with path.open("x") as out, Flash() as api:
        tape = Tape("decision04", DesignModel(api), limit=2 * SCALE)
        print(
            json.dumps(dict(seed=secrets.token_hex(32), protocol=binding())), file=out, flush=True
        )
        for i, (key, _, data, _) in enumerate(tasks(pack)):
            for name in order(i):
                row = dict(key=key, arm=name, calls=[])
                try:
                    result, _ = tape.exercise(ARMS[name], data, row["calls"])
                    print(key, name, result.status if result else "invalid", flush=True)
                finally:
                    print(json.dumps(row, separators=(",", ":")), file=out, flush=True)


def blind(pack, protocol, rows):
    require(
        set(protocol) == {"seed", "protocol"}
        and len(bytes.fromhex(protocol["seed"])) == 32
        and protocol["protocol"] == binding(),
        "Changed follow-up protocol",
    )
    tape = Tape("decision04", limit=2 * SCALE)
    panels = []
    positions = {}
    charges = {arm: [] for arm in ARMS}
    withheld = Counter()
    iterator = iter(rows)
    for i, (key, group, data, check) in enumerate(tasks(pack)):
        answers = {}
        for name in order(i):
            row = next(iterator)
            require(
                set(row) == {"key", "arm", "calls"} and row["key"] == key and row["arm"] == name,
                "Wrong writer case",
            )
            result, _ = tape.exercise(ARMS[name], data, row["calls"])
            charges[name].extend(writer_charges(row["calls"]))
            if not result or result == dialog.abstention():
                withheld[name] += 1
                answers[name] = None
            else:
                answers[name] = result.model_dump(exclude_none=True)
        labels = sorted(ARMS, key=lambda a: digest([protocol["seed"], key, a]))
        item = dict(id=key, designer=data, check=check)
        for side, name in zip(("left", "right"), labels, strict=True):
            item[side] = answers[name]
            positions[key, side] = (group, name, answers[name] is not None)
        panels.append(item)
    require(next(iterator, None) is None and len(panels) == 22, "Unexpected writer log length")
    costs = {name: usage(bills) for name, bills in charges.items()}
    return (
        panels,
        positions,
        dict(
            log=digest([protocol, *rows]),
            panels=digest(panels),
            usage=costs,
            withheld=dict(withheld),
        ),
    )


def score(positions, marks):
    counts = {}
    axes = ("feasible", "addresses", "test")
    for expected, row in zip(positions, marks, strict=True):
        group, arm, valid = positions[expected]
        require(
            list(row) == ["id", "side", *axes, "reason"]
            and expected == (row["id"], row["side"])
            and row["reason"].isprintable()
            and 10 <= len(row["reason"]) <= 300,
            "Invalid follow-up review",
        )
        require(
            all(row[k] in ("0", "1") for k in axes) and (valid or all(row[k] == "0" for k in axes)),
            "Missing or withheld answer rated",
        )
        cell = counts.setdefault(group, {}).setdefault(arm, Counter())
        cell.update({k: int(row[k]) for k in axes})
        cell.update(n=1, passed=int(all(row[k] == "1" for k in axes)))
    eligible = (
        all(
            counts[group]["choice"][k] >= counts[group]["fixed"][k]
            for group in ("fixed", "editable")
            for k in ("feasible", "passed")
        )
        and counts["editable"]["choice"]["passed"] > counts["editable"]["fixed"]["passed"]
    )
    return dict(results=counts, review=digest(marks), eligible=eligible)


def read(pack, path):
    first, *rows = lines(path)
    return blind(pack, first, rows)


def evaluate(pack):
    _, positions, receipt = read(pack, LOG)
    return dict(**receipt, **score(positions, list(tsv(REVIEW))))


def verify(pack):
    result = evaluate(pack)
    require(result == json.loads(SCORE.read_bytes()), "Follow-up results changed")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--live", type=Path)
    mode.add_argument("--assess", nargs=2, type=Path, metavar=("LOG", "OUT"))
    mode.add_argument("--write", action="store_true")
    args = parser.parse_args()
    pack = expanded_pack()
    if args.live:
        record(pack, args.live)
    elif args.assess:
        log, out = args.assess
        panels, _, receipt = read(pack, log)
        write(out, panels)
        print(receipt)
    elif args.write:
        report = evaluate(pack)
        write(SCORE, report)
        print(report)
    else:
        print(verify(pack))


if __name__ == "__main__":
    main()
