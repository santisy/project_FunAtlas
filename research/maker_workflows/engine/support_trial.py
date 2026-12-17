"""Repeat only the final independent check without exposing the old decision or rubric."""

import argparse
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack

from funatlas.flash import Flash
from funatlas.studio import account_reader, snapshot, support_check
from funatlas.studio.billing import SCALE
from funatlas.studio.discovery import describe
from funatlas.studio.reader import no_duplicates

from .bench import ROOT, read, write
from .bounded import BoundedTape as Tape
from .meter import EngineMeter


def verify(hosted=False, careful=False):
    corpus = snapshot.load().pack
    jobs = []
    for study in ("original", "confirm"):
        for q, values in read(ROOT / study / "results.json").items():
            turns = values["candidate"]["turns"]
            if len(turns) == 1:
                jobs.append((study, q, turns[0]["result"]))
    with ExitStack() as stack:
        meter = (
            EngineMeter(stack.enter_context(Flash()), ceiling=275 * SCALE // 100)
            if hosted
            else None
        )

        def one(job):
            study, q, old = job
            if not old or "assessment" not in old:
                return q, dict(result=old, cost=0, verdict="other_route")
            ask = old["searches"][0]
            keys = old["retrieved"]
            rows = describe(corpus, old["edition"], keys).records
            if keys:
                saved = ROOT / "calls" / study / q / "candidate"
                calls = [read(f) for f in sorted(saved.glob("*.json"))]
                content = [
                    c["reply"]["content"] for c in calls if c["label"].endswith("-read-accounts")
                ][-1]
                pick = account_reader.Selection.model_validate(
                    json.loads(content, object_pairs_hook=no_duplicates),
                    context=dict(accounts=rows),
                )
            else:
                pick = account_reader.Selection(fit="none")
            before = account_reader.resolve(pick, rows)
            if before.reading.key != old["assessment"]["selection"]["key"]:
                raise ValueError("Different selection before review")
            name = "careful" if careful and before.reading.fit == "direct" else "support"
            dest = ROOT / "calls" / name / q
            call = Tape(dest, name + "-" + q, meter)
            receipts = []
            result, verdict = support_check.review(
                call,
                receipts,
                ask,
                before,
                reasoning_tokens=2400 if careful else 0,
                drop_unrelated=not careful,
            )
            call.complete()
            return q, dict(
                result=result.decision.model_dump(mode="json"),
                selection=result.reading.model_dump(mode="json"),
                verdict=verdict,
                cost=call.cost,
                receipts=[r.model_dump(mode="json") for r in receipts],
            )

        with ThreadPoolExecutor(max_workers=3) as workers:
            results = dict(workers.map(one, jobs))
    path = ROOT / ("careful.json" if careful else "support.json")
    if path.exists() and read(path) != results:
        raise ValueError("Different response from saved prompts")
    write(path, results)
    print(
        Counter(r["verdict"] for r in results.values()),
        sum(r["cost"] for r in results.values()) / SCALE,
    )
    return results


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--hosted", action="store_true")
    ap.add_argument("--careful", action="store_true")
    args = ap.parse_args()
    verify(args.hosted, args.careful)
