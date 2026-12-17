"""Development check of proposal shape, output limits and priority of corrections."""

import argparse
import csv
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack

from funatlas.flash import Flash
from funatlas.studio.billing import SCALE

from . import initial_experiment, split_writer
from .bench import ROOT, read, write
from .bounded import BoundedTape
from .confirm_hosted import AUTHORS, author_file, digest
from .meter import EngineMeter

# Three deliberately difficult public failures. No generalization score from this run.
DEVELOPMENT = ("n03", "n06", "s09")


def prompts():
    items = {}
    for name, expected in AUTHORS.items():
        path = author_file(name)
        if digest(path.read_bytes()) != expected:
            raise ValueError("Unexpected study input")
        with path.open() as f:
            for i, row in enumerate(csv.DictReader(f, delimiter="\t"), 1):
                q = f"{name[0]}{i:02}"
                if q in DEVELOPMENT:
                    items[q] = row
    return items


def run(hosted=False, split=False):
    name = "split" if split else "experiment"
    writer = split_writer if split else initial_experiment
    with ExitStack() as stack:
        meter = (
            EngineMeter(stack.enter_context(Flash()), ceiling=305 * SCALE // 100)
            if hosted
            else None
        )

        def one(pair):
            q, item = pair
            tape = BoundedTape(ROOT / "calls" / name / q, name + "-" + q, meter)
            context = dict(
                turn=1,
                game=item["brief"],
                prior=[],
                playtest="",
                ask=item["question"],
                previous_suggestion="",
                intent="design",
                scope={},
            )
            answers = []
            for turn in (1, 2):
                receipts = []
                try:
                    draft = writer.propose(tape, receipts, context)
                except RuntimeError as exc:
                    if str(exc) != "Flash returned an invalid answer. No turn was saved.":
                        raise
                    draft = None
                answers.append(
                    dict(
                        result=draft.model_dump(mode="json") if draft else None,
                        receipts=[r.model_dump(mode="json") for r in receipts],
                    )
                )
                if turn == 1 and draft:
                    context.update(
                        turn=2,
                        prior=[dict(field="question", turn=1, text=item["question"])],
                        playtest=item["observation"],
                        ask=item["followup"],
                        previous_suggestion=draft.answer[:650],
                    )
                elif turn == 1:
                    break
            tape.complete()
            print(
                q,
                len(tape.calls),
                tape.cost / SCALE,
                [s["result"]["status"] if s["result"] else None for s in answers],
                flush=True,
            )
            return q, dict(outputs=answers, cost=tape.cost)

        with ThreadPoolExecutor(max_workers=3) as workers:
            outcomes = dict(workers.map(one, prompts().items()))
    path = ROOT / (name + ".json")
    if path.exists() and read(path) != outcomes:
        raise ValueError("Replay mismatch")
    write(path, outcomes)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--hosted", action="store_true")
    parser.add_argument("--split", action="store_true")
    args = parser.parse_args()
    run(args.hosted, args.split)
