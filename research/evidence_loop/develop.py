"""Replay the previous 24 public tasks and try an intervention before analogies."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from funatlas.flash import Flash
from funatlas.studio.controlled_design import propose
from funatlas.studio.fieldwork import expanded_pack
from scripts.studio.first_turn import protocol, run

from .meter import StudyMeter, Tape, exclusive, read

DEV = Path(".cache/v05/dev/controlled")


def previous():
    p = protocol
    registered, jobs = p.verified(p.ROOT)
    plans = p.read(p.ROOT / "contexts.json")
    tape = run.Tape(p.ROOT, registered)
    manifest, contexts = run.plans(expanded_pack(), tape, jobs, registered, previous=plans)
    if manifest != plans:
        raise ValueError("Earlier contexts changed")
    _, panels = run.answers(tape, jobs, contexts)
    if panels != p.read(p.ROOT / "panels.json"):
        raise ValueError("Earlier output changed")
    return contexts


def attempt(tape, context):
    try:
        return propose(tape, [], context).model_dump(exclude_none=True)
    except RuntimeError as err:
        if str(err) in {
            "Flash returned an invalid answer. No turn was saved.",
            "Incomplete study reply",
        }:
            return {"status": "invalid"}
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    contexts = previous()
    print("Matched all prior requests and outputs.")
    live = StudyMeter(Flash()) if args.live else None

    def process(i):
        folder = DEV / i
        tape = Tape(folder / "calls", "controlled", live)
        output = attempt(tape, contexts[i])
        tape.complete()
        target = folder / "result.json"
        if args.live and not target.exists():
            exclusive(target, output)
        if read(target) != output:
            raise ValueError("Development result drift")
        print(i, output["status"], len(tape.calls), tape.cost / 1e8)
        return tape.cost

    with ThreadPoolExecutor(max_workers=2) as workers:
        print("Total", sum(workers.map(process, contexts)) / 1e8)


if __name__ == "__main__":
    main()
