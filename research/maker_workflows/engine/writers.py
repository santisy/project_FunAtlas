"""Paired writer inputs with the original planner, query filters and retrieval budget."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack

from funatlas.flash import Flash
from funatlas.studio.billing import SCALE
from funatlas.studio.consultation import respond
from funatlas.studio.design_dialogue import offer, research, writer_input
from funatlas.studio.engine import Request
from funatlas.studio.revision_types import ReviewState
from funatlas.studio.source_review import interpret
from research.evidence_loop.meter import Tape
from research.maker_workflows.development_cases import cases

from . import first_writer
from .bench import ROOT, read, write
from .meter import EngineMeter
from .vectors import temporary

ARMS = ("standard", "empty", "typed")


def bill(call):
    call.complete()
    return dict(
        cost=call.cost,
        ms=sum(v["reply"]["ms"] for v in call.calls),
        digests=[v["reply"]["input_sha256"] for v in call.calls],
    )


def attempt(library, case, meter):
    params = case.parameters()
    params.pop("new_project")
    request = Request.model_validate(params)
    q = case.id
    folder = ROOT / "calls" / "writers" / q
    planner = Tape(folder / "plan", "dev-" + q + "-plan", meter)
    plan_error = None
    initial = None
    offered = []
    try:
        plan, retained = interpret(planner, [], request, [], library.pack)
        if plan.intent == "design" and not plan.draw:
            pool = research(library, request, plan, retained, 1, reviews=ReviewState())
            if not pool.scope.conflict and not pool.pins:
                initial = writer_input(request, [], plan.intent, retained, pool.scope, None)
                offered = pool.candidates(library)
        if initial is None:
            plan_error = "No compatible proposal route"
    except RuntimeError as exc:
        if "invalid answer" not in str(exc):
            raise
        plan_error = str(exc)
    rows = {}
    offset = int(q[1:]) % len(ARMS)
    for arm in ARMS[offset:] + ARMS[:offset]:
        call = Tape(folder / arm, "dev-" + q + "-" + arm, meter)
        failure = plan_error
        keys = []
        reply = None
        context_digest = None
        if initial:
            context = {**initial, "prior": [], "evidence": []}
            keys = [
                r.key
                for r in offer(
                    library.pack, offered if arm == "standard" else [], context, ReviewState()
                )
            ]
            draft = first_writer.propose if arm == "typed" else respond
            try:
                obj = draft(call, [], context)
                reply = obj.model_dump()
                for ref in obj.references:
                    if ref.key not in keys or ref.excerpt != library.pack.notes[ref.key].statement:
                        raise ValueError("Unbound transfer")
            except RuntimeError as exc:
                if "invalid answer" not in str(exc):
                    raise
                failure = str(exc)
            context_digest = call.calls[0]["reply"]["input_sha256"]
        rows[arm] = dict(
            visible=keys, result=reply, error=failure, context_digest=context_digest, **bill(call)
        )
    return dict(id=q, planner=bill(planner), arms=rows, edition=library.edition)


def run(hosted):
    prompts = [c for c in cases() if c.group == "first_turn"]
    if len(prompts) != 24:
        raise ValueError("Incomplete development cases")
    folder = ROOT / "writers"
    folder.mkdir(parents=True, exist_ok=True)
    with temporary() as lib, ExitStack() as stack:
        meter = (
            EngineMeter(stack.enter_context(Flash()), ceiling=255 * SCALE // 100)
            if hosted
            else None
        )
        results = {}
        with ThreadPoolExecutor(max_workers=3) as workers:
            for obj in workers.map(lambda c: attempt(lib, c, meter), prompts):
                target = folder / (obj["id"] + ".json")
                if target.exists() and read(target) != obj:
                    raise ValueError("Changed writer trial")
                write(target, obj)
                results[obj["id"]] = obj
                print(
                    obj["id"],
                    "errors",
                    sum(1 for v in obj["arms"].values() if v["error"]),
                    "CNY",
                    sum(
                        (v["planner"]["cost"] + sum(r["cost"] for r in v["arms"].values()))
                        for v in results.values()
                    )
                    / SCALE,
                    flush=True,
                )
    write(ROOT / "writer-comparison.json", results)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--hosted", action="store_true")
    run(ap.parse_args().hosted)
