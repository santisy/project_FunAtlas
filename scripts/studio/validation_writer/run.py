"""Execute the fixed writer comparison on independent cases or audit every saved attempt."""

import argparse
import fcntl
import os
from collections import Counter
from contextlib import ExitStack
from datetime import UTC, datetime
from pathlib import Path

from funatlas.config import Settings
from funatlas.flash import Flash, request_digest
from funatlas.studio import deliberate
from funatlas.studio import design_dialogue as dialog
from funatlas.studio.billing import reserved
from funatlas.studio.design_model import DesignModel
from funatlas.studio.discovery import describe
from funatlas.studio.fieldwork import expanded_pack
from funatlas.studio.service import open_library

from ..first_turn import protocol as first
from ..first_turn import run as old
from ..host import digest, verify
from . import protocol as p
from . import report


class Tape(old.Tape):
    def __init__(self, root, locked, model=None):
        super().__init__(root, locked, model)
        self.inputs = {}
        self.counts = Counter()

    def __call__(self, stage, body):
        verify(self.units + reserved(body) <= p.CAP, "Validation ceiling reached")
        index, arm = self.label.split("/")
        count = self.counts[self.label]
        verify(count < 2, "Unregistered retry")
        if arm == "planner":
            verify(stage == "understand" and not self.inputs, "Unexpected planner")
        else:
            expected = "answer" if arm.startswith("original") else "deliberate"
            verify(
                stage == expected
                and request_digest(body) == self.inputs[index]["requests"][arm][count],
                "Changed writer input",
            )
        self.counts[self.label] += 1
        return super().__call__(stage, body)


def prepare(tape, locked, pack, cases, jobs, previous, lib):
    inputs, rows = {}, {}
    for job in jobs:
        i = str(job["index"])
        req = p.request(cases[int(i)])
        tape.label = f"{i}/planner"
        result, error = old.attempt(dialog.plan_turn, tape, [], req, [], pack)
        if error:
            rows[i] = {"failure": error}
            continue
        plan, retained = result
        if lib is None:
            candidates = describe(pack, first.EDITION, previous["rows"][i]["candidates"]).records
        else:
            pool = dialog.research(lib, req, plan, retained, 1)
            candidates = pool.candidates(lib)
        data = old.context(pack, req, result, candidates)
        if lib is not None:
            verify(data["scope"] == pool.scope.model_dump(), "Changed scope")
        inputs[i] = data
        rows[i] = {
            "candidates": [row.key for row in candidates],
            "supplied": [row["key"] for row in data["evidence"]],
            "requests": p.writer_hashes(data),
        }
    cutoff = datetime.fromisoformat(previous["utc"]) if previous else datetime.now(UTC)
    verify(tape.time <= cutoff, "Late planner")
    tape.time = cutoff
    tape.inputs = rows
    return inputs, {
        "utc": cutoff.isoformat(),
        "registration": digest(locked),
        "receipts": digest(tape.calls[: tape.cursor]),
        "rows": rows,
    }


def compare(tape, cases, jobs, manifest, inputs):
    states, panels = {}, {}
    for job in jobs:
        i = str(job["index"])
        answers, states[i] = {}, {}
        for arm in job["generation"]:
            tape.label = f"{i}/{arm}"
            writer = dialog.write_decision if arm.startswith("original_") else deliberate.write
            draft, error = None, "no_plan"
            if i in inputs:
                draft, error = old.attempt(writer, tape, [], p.window(inputs[i], arm))
            states[i][arm] = {
                "status": error or draft.status,
                "cited": [r.key for r in draft.references] if draft else [],
            }
            answers[arm] = old.visible(draft)
        case = cases[int(i)]
        panels[job["label"]] = {
            "request": p.request(case).model_dump(exclude_defaults=True),
            "criterion": case["criterion"],
            "answers": {k: answers[arm] for k, arm in job["answers"].items()},
        }
    tape.complete()
    panel = {"axes": list(first.AXES), "cases": dict(sorted(panels.items()))}
    return panel, {
        "states": states,
        "contexts": digest(manifest),
        "calls": digest(tape.calls),
        "panels_sha256": digest(panel),
    }


def execute(mode, root, pack, lib=None, model=None):
    locked, cases, jobs = p.verified(root)
    verify(pack.revision == locked["dataset"], "Wrong dataset")
    planning = mode == "plan"
    path = root / "contexts.json"
    tape = Tape(root, locked, model if planning else None)
    previous = None if planning else first.read(path)
    inputs, manifest = prepare(tape, locked, pack, cases, jobs, previous, lib)
    if planning:
        tape.complete()
        first.write(path, manifest)
        print("Input commitment", digest(manifest))
        return
    verify(previous == manifest, "Changed candidate records or inputs")
    tape.model = model
    panels, sealed = compare(tape, cases, jobs, manifest, inputs)
    if mode == "write":
        folder = root / "masked"
        folder.mkdir()
        first.write(folder / "panels.json", panels)
        (folder / "directions.md").write_text(first.DIRECTIONS)
        first.write(root / "sealed.json", sealed)
        print("Panel commitment", digest(panels))
        return
    verify(sealed == first.read(root / "sealed.json"), "Changed answer replay")
    if mode == "proof":
        print("Panel commitment", digest(panels))
        return
    summary = report.summarize(root, jobs, panels, sealed, tape.calls)
    if mode == "score":
        first.write(root / "panels.json", panels)
        first.write(root / "report.json", summary)
    verify(panels == first.read(root / "panels.json"), "Changed panels")
    verify(summary == first.read(root / "report.json"), "Changed scores")
    print("Verified", len(jobs), "cases,", len(tape.calls), "requests,", digest(summary))
    return summary


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=("seal", "plan", "write", "proof", "score", "check", "rerank"))
    cli.add_argument("--root", type=Path, default=p.ROOT)
    cli.add_argument("--cases", type=Path, default=p.ROOT / "cases.json")
    cli.add_argument("--live", action="store_true")
    args = cli.parse_args()
    verify(args.live == (args.mode in {"plan", "write"}), "Only plan and write require --live")
    if args.mode in {"seal", "plan", "write", "score"}:
        os.umask(0o077)
        verify(args.root.resolve() != p.ROOT.resolve(), "Use a new private directory")
    if args.mode == "seal":
        p.seal(args.root, args.cases)
        return
    with ExitStack() as stack:
        model, lib = None, None
        if args.live:
            guard = stack.enter_context((args.root / ".lock").open("a+"))
            fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
            target = "contexts.json" if args.mode == "plan" else "sealed.json"
            verify(not (args.root / target).exists(), "Already sealed")
            model = DesignModel(stack.enter_context(Flash()))
        if args.mode in {"plan", "rerank"}:
            lib = stack.enter_context(open_library(Settings(), expanded=True))
            verify(
                lib.encoder is not None and lib.edition == first.EDITION and lib.reviews is None,
                "Expected the original expanded vector edition",
            )
        execute(args.mode, args.root, lib.pack if lib else expanded_pack(), lib, model)


if __name__ == "__main__":
    main()
