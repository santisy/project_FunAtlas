"""Same public question and initial plan, same v0.5 hybrid index. No follow-up calls."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from functools import partial
from hashlib import sha256

from funatlas.flash import Flash
from funatlas.studio import account_reader
from funatlas.studio.billing import SCALE
from funatlas.studio.design_dialogue import offer, writer_input
from funatlas.studio.discovery import describe
from funatlas.studio.revision_types import ReviewState
from funatlas.studio.source_answer import fact
from research.evidence_loop.meter import Tape
from research.maker_workflows.effects.public_replay import restore

from .bench import EFFECTS, ROOT, public_makers, read, write
from .first_reader import read_early
from .meter import EngineMeter
from .screening import pool_for, replay

ARMS = ("writer", "compact", "broad", "rerank")


def trial(task, *, lib, prompts, lists, vectors, plans, live):
    q, arm = task
    prompt = prompts[q]
    question = prompt["question"]
    pool = pool_for(prompt, vectors[q])
    keys = lists[q]["windows"]["hybrid" if arm in ("writer", "compact") else "hybrid-reader"]
    # Reuse the two pilot calls with byte-identical requests, including their failures.
    if q == "h07" and arm in ("compact", "broad"):
        label = "hybrid" if arm == "compact" else "hybrid-reader"
        calls = Tape(ROOT / "calls" / "pilot" / label, "pilot", None)
    else:
        calls = Tape(ROOT / "calls" / "components" / q / arm, f"cmp-{arm}-{q}", live)
    receipts = []
    selection = None
    visible = keys
    error = None
    result = None
    try:
        if arm == "writer":
            req, plan, retained, _ = restore(lib.pack, prompt, plans[q])
            context = writer_input(req, [], plan.intent, retained, pool.scope, None)
            shown = offer(
                lib.pack, describe(lib.pack, lib.edition, keys).records, context, ReviewState()
            )
            if [r.key for r in shown] != keys:
                raise ValueError("Evidence budget drift")
            result = fact(calls, receipts, context)
        else:
            if arm == "rerank":
                initial, visible = account_reader.rerank(
                    lib, calls, receipts, question, pool, keys, ReviewState()
                )
                if initial != keys:
                    raise ValueError("Shortlist drift")
            outcome = read_early(lib, calls, receipts, question, pool, visible, ReviewState())
            result = outcome.decision
            selection = outcome.reading.model_dump()
            if [r.key for r in outcome.offered] != visible:
                raise ValueError("Screen drift")
    except RuntimeError as exc:
        if len(calls.calls) < 1 or "budget" in str(exc) or "cap" in str(exc) or "HTTP" in str(exc):
            raise
        error = str(exc)
    calls.complete()
    if result:
        for ref in result.references:
            if ref.key not in visible or ref.excerpt != lib.pack.notes[ref.key].statement:
                raise ValueError("Unbound citation")
    output = dict(
        arm=arm,
        question=q,
        pool=keys,
        visible=visible,
        reading=selection,
        result=result.model_dump() if result else None,
        error=error,
        cost=calls.cost,
        calls=[item["reply"]["input_sha256"] for item in calls.calls],
        ms=sum(item["reply"]["ms"] for item in calls.calls),
    )
    return output


def run(hosted=False, workers=3):
    lib, lists = replay()
    prompts = public_makers()
    inputs = dict(
        lib=lib,
        prompts=prompts,
        lists=lists,
        vectors=read(ROOT / "vectors-original.json"),
        plans=read(EFFECTS / "plans.json"),
    )
    trial_order = sorted(
        ((q, a) for a in ARMS for q in prompts), key=lambda t: sha256(str(t).encode()).digest()
    )
    target = ROOT / "components"
    target.mkdir(exist_ok=True)
    with ExitStack() as stack:
        meter = (
            EngineMeter(stack.enter_context(Flash()), ceiling=120 * SCALE // 100)
            if hosted
            else None
        )
        with ThreadPoolExecutor(max_workers=workers) as jobs:
            outputs = []
            for obj in jobs.map(partial(trial, **inputs, live=meter), trial_order):
                path = target / f"{obj['question']}-{obj['arm']}.json"
                if path.exists() and read(path) != obj:
                    raise ValueError("Saved result changed")
                write(path, obj)
                outputs.append(obj)
                if len(outputs) % 10 == 0:
                    print(
                        "Responses",
                        len(outputs),
                        "cost",
                        sum(o["cost"] for o in outputs) / SCALE,
                        "failures",
                        sum(bool(o["error"]) for o in outputs),
                        flush=True,
                    )
    write(ROOT / "components.json", outputs)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--hosted", action="store_true")
    run(p.parse_args().hosted)
