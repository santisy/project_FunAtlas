"""Second reader comparison on disclosed maker questions only. No model grades."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from hashlib import sha256

from funatlas.flash import Flash
from funatlas.studio import account_reader
from funatlas.studio.billing import SCALE
from funatlas.studio.revision_types import ReviewState
from research.evidence_loop.meter import Tape

from .bench import ROOT, public_makers, read, write
from .meter import EngineMeter
from .pages_trial import pages
from .screening import pool_for, replay

ARMS = ("single", "staged", "pages")


def run(hosted=False):
    lib, lists = replay(pages())
    prompts = public_makers()
    vectors = read(ROOT / "vectors-original.json")
    with ExitStack() as stack:
        meter = (
            EngineMeter(stack.enter_context(Flash()), ceiling=165 * SCALE // 100)
            if hosted
            else None
        )

        def one(task):
            q, arm = task
            question = prompts[q]["question"]
            visible = lists[q]["windows"]["page-reader" if arm == "pages" else "hybrid-reader"]
            pool = pool_for(prompts[q], vectors[q])
            cost = 0
            ms = 0
            pre = []
            if arm == "staged":
                prior = Tape(ROOT / "calls" / "components" / q / "rerank", f"cmp-rerank-{q}")
                full, selected = account_reader.rerank(
                    lib, prior, [], question, pool, visible, ReviewState()
                )
                if full != visible:
                    raise ValueError("Staged initial input differs")
                visible = selected
                pre = [r["reply"] for r in prior.calls]
                cost = prior.cost
                ms = sum(row["ms"] for row in pre)
            call = Tape(ROOT / "calls" / "calibration" / q / arm, f"c2-{q}-{arm}", meter)
            result = None
            reading = None
            failure = None
            try:
                outcome = account_reader.read(lib, call, [], question, pool, visible, ReviewState())
                result = outcome.decision.model_dump()
                reading = outcome.reading.model_dump()
                if [r.key for r in outcome.offered] != visible:
                    raise ValueError("Unexpected record truncation")
            except RuntimeError as exc:
                if "invalid answer" not in str(exc):
                    raise
                failure = str(exc)
            call.complete()
            calls = [r["reply"] for r in call.calls]
            return dict(
                arm=arm,
                question=q,
                visible=visible,
                result=result,
                error=failure,
                reading=reading,
                cost=call.cost + cost,
                incremental=call.cost,
                ms=ms + sum(i["ms"] for i in calls),
                calls=[x["input_sha256"] for x in pre + calls],
            )

        tasks = sorted(
            ((q, arm) for q in prompts for arm in ARMS),
            key=lambda t: sha256(str(t).encode()).digest(),
        )
        outputs = []
        with ThreadPoolExecutor(max_workers=3) as jobs:
            for obj in jobs.map(one, tasks):
                outputs.append(obj)
                if len(outputs) % 10 == 0:
                    print(
                        len(outputs),
                        "cost",
                        sum(o["incremental"] for o in outputs) / SCALE,
                        "errors",
                        sum(bool(o["error"]) for o in outputs),
                        flush=True,
                    )
        target = ROOT / "calibration.json"
        if target.exists() and read(target) != outputs:
            raise ValueError("Changed outputs")
        write(target, outputs)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--hosted", action="store_true")
    run(ap.parse_args().hosted)
