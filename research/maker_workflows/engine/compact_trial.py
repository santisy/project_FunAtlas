"""Run the revised writer at identical limits and admit no hand repairs."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack

from funatlas.flash import Flash
from funatlas.studio import rule_writer
from funatlas.studio.billing import SCALE
from research.evidence_loop.meter import Tape
from research.maker_workflows.development_cases import cases

from .bench import ROOT, read, write
from .meter import EngineMeter
from .writers import bill


def trial(hosted=False):
    prior = read(ROOT / "writer-comparison.json")
    tasks = [c for c in cases() if c.id in prior]
    if len(tasks) != 24 or any(row["arms"]["empty"]["error"] for row in prior.values()):
        raise ValueError("Expected the identical 24 usable maker contexts")
    with ExitStack() as stack:
        meter = (
            EngineMeter(stack.enter_context(Flash()), ceiling=215 * SCALE // 100)
            if hosted
            else None
        )

        def one(c):
            call = Tape(ROOT / "calls" / "writers" / c.id / "literal", "literal-" + c.id, meter)
            context = dict(
                ask=c.question,
                game=c.brief,
                playtest=c.observation,
                turn=1,
                intent="design",
                scope={},
                evidence=[],
            )
            obj = None
            failure = None
            try:
                obj = rule_writer.propose(call, [], context).model_dump()
            except RuntimeError as exc:
                if "invalid answer" not in str(exc):
                    raise
                failure = str(exc)
            return dict(id=c.id, result=obj, error=failure, visible=[], **bill(call))

        out = {}
        with ThreadPoolExecutor(max_workers=3) as jobs:
            for item in jobs.map(one, tasks):
                out[item["id"]] = item
                print(item["id"], item["error"] or item["result"]["status"], flush=True)
    target = ROOT / "literal.json"
    if target.exists() and read(target) != out:
        raise ValueError("Trial changed")
    write(target, out)
    print("Cost", sum(v["cost"] for v in out.values()) / SCALE)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--hosted", action="store_true")
    trial(p.parse_args().hosted)
