"""Re-score the same maker questions with one separate writer. No new retrieval or reviewer calls."""

import argparse
import fcntl
import os
from collections import Counter
from contextlib import ExitStack
from pathlib import Path

from funatlas.flash import Flash, request_digest
from funatlas.studio import deliberate
from funatlas.studio.billing import reserved
from funatlas.studio.design_model import DesignModel
from funatlas.studio.fieldwork import expanded_pack

from ..first_turn import protocol as first
from ..first_turn import run as old
from ..host import digest, verify
from . import protocol as p
from . import report


class Tape(old.Tape):
    """Enforce the candidate's separate ceiling and both precomputed request digests."""

    def __init__(self, root, locked, model=None):
        super().__init__(root, locked, model)
        self.inputs = locked["inputs"]
        self.counts = Counter()

    def __call__(self, stage, body):
        verify(self.units + reserved(body) <= p.CAP, "Deliberate study ceiling reached")
        attempt = self.counts[self.label]
        item = self.inputs[self.label.replace("candidate_", "")]
        verify(
            attempt < 2
            and stage == "deliberate"
            and request_digest(body) == item["retry" if attempt else "initial"],
            "Unregistered request",
        )
        self.counts[self.label] += 1
        return super().__call__(stage, body)


def compare(tape, records, original, jobs, locked):
    panels = {}
    outcomes = {}
    for job in jobs:
        index = str(job["index"])
        item = records[index]
        answers = dict(item["answers"])
        statuses = {arm: original[index][arm] for arm in answers}
        for source in job["conditions"]:
            arm = f"candidate_{source}"
            tape.label = f"{index}/{arm}"
            draft, error = old.attempt(deliberate.write, tape, [], item[source])
            statuses[arm] = {
                "status": error or draft.status,
                "cited": [r.key for r in draft.references] if draft else [],
            }
            answers[arm] = old.visible(draft)
        outcomes[index] = statuses
        panels[job["label"]] = {
            "request": item["request"],
            "criterion": item["criterion"],
            "answers": {label: answers[arm] for label, arm in job["answers"].items()},
        }
    tape.complete()
    panel = {"axes": list(first.AXES), "cases": dict(sorted(panels.items()))}
    return panel, {
        "registration": digest(locked),
        "states": outcomes,
        "panels_sha256": digest(panel),
        "calls": digest(tape.calls),
    }


def execute(mode, root, pack):
    records, earlier, original = p.baseline(pack)
    if mode == "seal":
        p.seal(root, records)
        return
    locked, jobs = p.verified(root, records)
    with ExitStack() as stack:
        model = None
        if mode == "write":
            guard = stack.enter_context((root / ".lock").open("a+"))
            fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
            verify(not (root / "sealed.json").exists(), "Already sealed")
            model = DesignModel(stack.enter_context(Flash()))
        tape = Tape(root, locked, model)
        panels, sealed = compare(tape, records, original, jobs, locked)
    if mode == "write":
        folder = root / "masked"
        folder.mkdir()
        first.write(folder / "panels.json", panels)
        (folder / "directions.md").write_text(first.DIRECTIONS)
        first.write(root / "sealed.json", sealed)
        print("Masked panel commitment", digest(panels))
        return
    verify(sealed == first.read(root / "sealed.json"), "Changed candidate responses")
    if mode == "proof":
        print("Masked panel commitment", digest(panels))
        return
    report_path = root / "report.json"
    if mode == "score":
        first.write(root / "panels.json", panels)
    verify(first.read(root / "panels.json") == panels, "Changed masked answers")
    stats = report.summarize(root, jobs, panels, sealed, earlier, tape.calls)
    if mode == "score":
        first.write(report_path, stats)
    verify(stats == first.read(report_path), "Changed scores")
    print("Verified", len(jobs), "cases,", len(tape.calls), "new calls,", digest(stats))
    return stats


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=("seal", "write", "proof", "score", "check"))
    cli.add_argument("--root", type=Path, default=p.ROOT)
    cli.add_argument("--live", action="store_true")
    args = cli.parse_args()
    verify(args.live == (args.mode == "write"), "Only write requires --live")
    if args.mode in {"seal", "write", "score"}:
        os.umask(0o077)
        verify(args.root.resolve() != p.ROOT.resolve(), "Use a private directory")
    execute(args.mode, args.root, expanded_pack())


if __name__ == "__main__":
    main()
