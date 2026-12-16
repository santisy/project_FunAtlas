"""Capture once or replay first-turn calls, including invalid responses and withdrawals."""

import argparse
import fcntl
import os
from contextlib import ExitStack
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

from funatlas.config import Settings
from funatlas.flash import MODEL, Completion, Flash, request_digest
from funatlas.studio import design_dialogue as dialog
from funatlas.studio import first_turn
from funatlas.studio.billing import FINGERPRINT, charged, reserved
from funatlas.studio.design_evidence import Coverage, scope_for
from funatlas.studio.design_model import DesignModel
from funatlas.studio.discovery import describe
from funatlas.studio.engine import _calculate, encode
from funatlas.studio.fieldwork import expanded_pack
from funatlas.studio.service import open_library

from ..host import digest, verify
from . import protocol as p
from . import report


class Truncated(Exception):
    """A non-stop finish has a bill but cannot produce advice."""


class Tape:
    """A paid continuation is permitted only after an exact replay of every saved request."""

    def __init__(self, root, registered, model=None):
        self.path = root / "calls.json"
        self.pending = root / ".pending"
        verify(not self.pending.exists(), "Unsettled call. Reconcile before continuing.")
        self.calls = p.read(self.path) if self.path.exists() else []
        self.cursor = self.units = 0
        self.time = datetime.fromisoformat(registered["utc"])
        self.model = model
        self.label = ""

    def __call__(self, stage, body):
        key = request_digest(body)
        amount = reserved(body)
        verify(self.units + amount <= p.CAP, "Study ceiling reached")
        header = {"label": self.label, "stage": stage}
        if self.cursor == len(self.calls):
            verify(self.model is not None, "Missing call in offline replay")
            p.write(self.pending, {**header, "sha256": key, "reserved": amount})
            reply = self.model.measure(stage, body)
            self.calls.append({**header, "reply": reply.model_dump(mode="json")})
            temp = self.path.with_suffix(".tmp")
            p.write(temp, self.calls)
            temp.replace(self.path)
            self.pending.unlink()
        row = self.calls[self.cursor]
        reply = Completion.model_validate(row["reply"])
        verify(
            digest(row) == digest({**header, "reply": reply.model_dump(mode="json")})
            and reply.input_sha256 == key
            and reply.model == MODEL
            and reply.fingerprint == FINGERPRINT
            and charged(reply) <= amount
            and reply.requested_at >= self.time,
            "Study receipt mismatch",
        )
        self.time = reply.requested_at
        self.cursor += 1
        self.units += charged(reply)
        if reply.finish != "stop":
            raise Truncated
        return reply

    def complete(self):
        verify(self.cursor == len(self.calls), "Unconsumed calls")


def attempt(operation, *args):
    try:
        return operation(*args), None
    except Truncated:
        return None, "truncated"
    except RuntimeError as error:
        if str(error) != "Flash returned an invalid answer. No turn was saved.":
            raise
        return None, "invalid_format"


def context(pack, req, result, candidates):
    """Rebuild the exact public one-turn input from planner output and frozen candidate IDs."""
    plan, retained = result
    scope = scope_for(
        pack,
        designer_text=" ".join(["", req.brief, req.question, req.observation]),
        titles=plan.titles,
        roles=plan.roles,
        app=None,
        channel=None,
        question=req.question,
        intent=plan.intent,
        genre=req.genre,
        coverage=plan.coverage if plan.intent != "rules" else Coverage(),
    )
    verify(
        len(candidates) == len({row.key for row in candidates}) <= 10
        and not (scope.conflict and candidates)
        and all(pack.genres[row.app] == req.genre for row in candidates)
        and all(not scope.apps or row.app in scope.apps for row in candidates)
        and all(not scope.channels or row.source in scope.channels for row in candidates),
        "Candidate escaped the maker's scope",
    )
    calculation = _calculate(plan)
    if calculation and plan.draw:
        stated = dialog.designer_lines([], 1, req.brief, req.question, req.observation)
        if not dialog.mentions(list(plan.draw.values()), stated):
            calculation = None
    data = dialog.writer_input(req, [], plan.intent, retained, scope, calculation)
    dialog.offer(pack, candidates, data)
    return data


def plans(pack, tape, jobs, locked, lib=None, previous=None):
    cases = p.fixtures()
    contexts = {}
    rows = {}
    for job in jobs:
        i = str(job["index"])
        tape.label = f"{i}/planner"
        req = p.request(cases[int(i)])
        result, error = attempt(dialog.plan_turn, tape, [], req, [], pack)
        if error:
            rows[i] = {"failure": error}
            continue
        plan, retained = result
        if lib is not None:
            pool = dialog.research(lib, req, plan, retained, 1)
            candidates = pool.candidates(lib)
        else:
            keys = previous["rows"][i]["candidates"]
            candidates = describe(pack, p.EDITION, keys).records
        data = context(pack, req, result, candidates)
        if lib is not None:
            verify(data["scope"] == pool.scope.model_dump(), "Planning scope diverged")
        contexts[i] = data
        rows[i] = {
            "candidates": [row.key for row in candidates],
            "supplied": [row["key"] for row in data["evidence"]],
            "sha256": sha256(encode(data).encode()).hexdigest(),
        }
    cutoff = datetime.fromisoformat(previous["utc"]) if previous else datetime.now(UTC)
    verify(cutoff >= tape.time, "Late planner response")
    tape.time = cutoff
    manifest = {
        "utc": cutoff.isoformat(),
        "registration": digest(locked),
        "receipts": digest(tape.calls[: tape.cursor]),
        "rows": rows,
    }
    return manifest, contexts


def visible(draft):
    if draft is None or draft.status != "proposal":
        return None
    return draft.model_dump(include={"answer", "mechanism", "contrast", "experiment"})


def answers(tape, jobs, contexts):
    cases = p.fixtures()
    panels, states = {}, {}
    for job in jobs:
        i = str(job["index"])
        case = cases[int(i)]
        arms, status, inputs, drafts = {}, {}, {}, {}
        for source in job["conditions"]:
            tape.label = f"{i}/original_{source}"
            draft, error = None, "no_plan"
            if i in contexts:
                data = contexts[i]
                inputs[source] = data if source == "offered" else {**data, "evidence": []}
                draft, error = attempt(dialog.write_decision, tape, [], inputs[source])
            drafts[source] = draft
            arms[f"original_{source}"] = draft
            status[f"original_{source}"] = error or draft.status
        for source in job["conditions"]:
            tape.label = f"{i}/checked_{source}"
            result, error = None, "no_draft"
            if drafts[source] is not None:
                result, error = attempt(first_turn.assess, tape, inputs[source], drafts[source])
            arms[f"checked_{source}"] = result.proposal if result else None
            status[f"checked_{source}"] = error or result.status
        states[i] = {
            arm: {
                "status": status[arm],
                "cited": [r.key for r in draft.references] if draft else [],
            }
            for arm, draft in arms.items()
        }
        panels[job["label"]] = {
            "request": p.request(case).model_dump(exclude_defaults=True),
            "criterion": case["criterion"],
            "answers": {label: visible(arms[arm]) for label, arm in job["answers"].items()},
        }
    tape.complete()
    return states, {"axes": list(p.AXES), "cases": dict(sorted(panels.items()))}


def execute(args):
    root = args.root
    if args.mode == "seal":
        p.seal(root)
        return
    locked, jobs = p.verified(root)
    planning = args.mode == "plan"
    writing = args.mode == "answer"
    verify(args.live == (planning or writing), "Only plan and answer require --live")
    path = root / "contexts.json"
    with ExitStack() as stack:
        model = None
        if args.live:
            guard = stack.enter_context((root / ".lock").open("a+"))
            fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
            verify(not (path if planning else root / "sealed.json").exists(), "Already sealed")
            model = DesignModel(stack.enter_context(Flash()))
        lib = None
        if planning or args.mode == "rerank":
            lib = stack.enter_context(open_library(Settings(), expanded=True))
            verify(
                lib.edition == p.EDITION and lib.encoder is not None and lib.reviews is None,
                "Use the original expanded vector edition",
            )
        pack = lib.pack if lib else expanded_pack()
        verify(pack.revision == locked["dataset"], "Dataset mismatch")
        tape = Tape(root, locked, model if planning else None)
        previous = None if planning else p.read(path)
        manifest, contexts = plans(pack, tape, jobs, locked, lib, previous)
        if planning:
            tape.complete()
            p.write(path, manifest)
            print("Context commitment", digest(manifest))
            return
        verify(manifest == previous, "Changed contexts")
        tape.model = model
        states, panels = answers(tape, jobs, contexts)
        sealed = {
            "contexts": digest(manifest),
            "calls": digest(tape.calls),
            "states": states,
            "panels_sha256": digest(panels),
        }
        if writing:
            folder = root / "masked"
            folder.mkdir()
            p.write(folder / "panels.json", panels)
            (folder / "directions.md").write_text(p.DIRECTIONS)
            p.write(root / "sealed.json", sealed)
            print("Panel commitment", digest(panels))
            return
        verify(sealed == p.read(root / "sealed.json"), "Advice replay diverged")
        if args.mode == "proof":
            print("Panel commitment", digest(panels))
            return
        result = report.summarize(root, jobs, manifest, sealed, panels, tape.calls)
        destination = root / "report.json"
        if args.mode == "score":
            p.write(destination, result)
        verify(result == p.read(destination), "Report mismatch")
        print("Verified", len(jobs), "cases,", len(tape.calls), "calls,", digest(result))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "mode", choices=("seal", "plan", "answer", "proof", "score", "check", "rerank")
    )
    cli.add_argument("--root", type=Path, default=p.ROOT)
    cli.add_argument("--live", action="store_true")
    args = cli.parse_args()
    if args.mode in {"seal", "plan", "answer"}:
        os.umask(0o077)
        verify(args.root.resolve() != p.ROOT.resolve(), "Use a separate private study directory")
    execute(args)


if __name__ == "__main__":
    main()
