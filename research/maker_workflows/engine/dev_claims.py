"""Hold the published candidates and both readings fixed. Only re-test claim support."""

import argparse
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack

from funatlas.encoder_assets import MODEL_REV
from funatlas.flash import Flash
from funatlas.studio import account_reader, snapshot
from funatlas.studio.discovery import describe
from funatlas.studio.indexing import edition_id
from research.evidence_loop.meter import Tape

from . import initial_claim, witness_claim
from .bench import ROOT, read
from .meter import EngineMeter
from .replication import save
from .sessions import panel


def run(hosted, show_panel=False, short=False):
    name = "answer-dev" if short else "support-dev"
    check = witness_claim if short else initial_claim
    folder = ROOT / name
    folder.mkdir(exist_ok=True)
    prior = ROOT / "replicate"
    items = {q: v for q, v in read(prior / "tasks.json").items() if v["kind"] != "design"}
    previous = read(prior / "results.json")
    if show_panel:
        panel(ROOT / (name + "-source"), read(folder / "results.json"), items, "source", 0)
        return
    bundle = snapshot.load().pack
    edition = edition_id(bundle, MODEL_REV)
    with ExitStack() as stack:
        meter = EngineMeter(stack.enter_context(Flash())) if hosted else None

        def trial(q):
            arms = previous[q]
            before = arms["candidate"]["turns"][0]["result"]
            test = before
            tape = Tape(ROOT / "calls" / name / q, f"{name}-{q}", meter)
            receipts = []
            assessment = before.get("assessment")
            if assessment and assessment["shortlist"]:
                path = ROOT / "calls" / "replicate" / q / "candidate"
                answers = [
                    item["reply"]
                    for item in map(read, sorted(path.glob("*.json")))
                    if item["label"].endswith("-read-accounts")
                ]
                if answers[-1]["input_sha256"] not in arms["candidate"]["turns"][0]["digests"]:
                    raise ValueError("Not the original reader")
                offered = describe(bundle, edition, assessment["shortlist"]).records
                pick = account_reader.Selection.model_validate(
                    json.loads(answers[-1]["content"]), context={"accounts": offered}
                )
                result = account_reader.resolve(pick, offered)
                if result.reading.key != assessment["selection"]["key"]:
                    raise ValueError("The selected account changed")
                final, verdict = check.verify(tape, receipts, items[q]["question"], result)
                test = final.decision.model_dump(mode="json") | dict(
                    assessment=dict(
                        selection=final.reading.model_dump(mode="json"), verification=verdict
                    ),
                    receipts=[r.model_dump(mode="json") for r in receipts],
                )
            tape.complete()
            # Only compare visible answers. No assertion of end-to-end performance.
            data = dict(
                published=arms["published"],
                verified=arms["candidate"],
                single=dict(cost=tape.cost, calls=len(tape.calls), turns=[dict(result=test)]),
            )
            save(folder / f"{q}.json", data)
            print(q, test["status"], round(tape.cost / 1e8, 6), flush=True)
            return q, data

        with ThreadPoolExecutor(3) as ex:
            results = dict(ex.map(trial, items))
    save(folder / "results.json", results)
    print("Total", sum(r["single"]["cost"] for r in results.values()) / 1e8)
    for prefix in ("t", "x", "ew"):
        print(
            prefix,
            Counter(
                r["single"]["turns"][0]["result"]["status"]
                for q, r in results.items()
                if q[0] in prefix
            ),
        )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--hosted", action="store_true")
    ap.add_argument("--short", action="store_true")
    ap.add_argument("--panel", action="store_true")
    args = ap.parse_args()
    run(args.hosted, args.panel, args.short)
