"""Test two source planners without including the target key in a model request."""

import argparse
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from hashlib import sha256
from pathlib import Path
from statistics import median

from funatlas.config import Settings
from funatlas.flash import MODEL, Completion, Flash, request_digest
from funatlas.studio import design_dialogue as dialog
from funatlas.studio.billing import FINGERPRINT, SCALE, charged
from funatlas.studio.consultation import plan_request
from funatlas.studio.design_evidence import channel_of
from funatlas.studio.design_model import DesignModel
from funatlas.studio.discovery import describe
from funatlas.studio.engine import Request
from funatlas.studio.fieldwork import expanded_pack
from funatlas.studio.service import open_library
from funatlas.studio.source_answer import DISCOVER

from .field.audit import lines, require, tsv
from .host import digest
from .isolation import ROOT
from .reference_questions import AUDITS, QUESTIONS, questions

DEST = QUESTIONS.parent
ARMS = ("original", "candidate")


class Research(DesignModel):
    def check_reservation(self, db, now, estimate):
        super().check_reservation(db, now, estimate)
        used = db.execute(
            "SELECT coalesce(sum(amount),0) FROM requests WHERE stage GLOB 'reference04-*'"
        ).fetchone()[0]
        if used + estimate > 2 * SCALE:
            raise RuntimeError("The reference comparison reached its CNY 2 peak limit.")


def materials(pack):
    fresh = questions(pack)
    prior = list(tsv(AUDITS / "dialogue/collection.tsv"))
    require(len(prior) == 72 and len(fresh) == 36, "Missing questions")
    return prior, fresh


def seal():
    files = [
        "docs/v04/reference-plan.md",
        "scripts/studio/reference_questions.py",
        "scripts/studio/reference_check.py",
        "src/funatlas/studio/source_answer.py",
        "src/funatlas/studio/consultation.py",
        "eval/v04/dialogue/retrieval-lock.json",
        "eval/v04/dialogue/retrieval.json",
        "eval/v04/dialogue/collection.tsv",
        "eval/v04/reference/questions.tsv",
    ]
    return {f: sha256((ROOT / f).read_bytes()).hexdigest() for f in files}


def ask(pack, request, arm, log, model=None):
    """Replay the exact prompt and parser. Store all attempted public completions."""
    cursor = 0

    def run(stage, body):
        nonlocal cursor
        if model is not None:
            receipt = model.measure("reference04-" + stage, body)
            log.append(receipt.model_dump(mode="json"))
        else:
            require(cursor < len(log), "Missing reference planner call")
            receipt = Completion.model_validate(log[cursor])
            require(receipt.model_dump(mode="json") == log[cursor], "Unexpected model fields")
        cursor += 1
        require(
            stage == "understand"
            and receipt.model == MODEL
            and receipt.fingerprint == FINGERPRINT
            and request_digest(body) == receipt.input_sha256
            and receipt.usage.prompt_tokens > 0
            and receipt.usage.completion_tokens > 0,
            "Changed model call",
        )
        if receipt.finish != "stop":
            raise RuntimeError("Incomplete reference plan")
        return receipt

    receipts = []
    try:
        if arm == "original":
            answer = dialog.plan_turn(run, receipts, request, [], pack)
        else:
            require(arm == "candidate", "Unknown planner")
            answer = plan_request(run, receipts, request, [], pack, instruction=DISCOVER)
    except RuntimeError as exc:
        if str(exc) not in (
            "Flash returned an invalid answer. No turn was saved.",
            "Incomplete reference plan",
        ):
            raise
        answer = None
    require(1 <= cursor == len(log) <= 2, "Missing or excessive planner attempts")
    return answer


def public_request(row):
    return Request(question=row["question"], brief=row["history"])


def tasks(prior, fresh):
    for row in prior:
        yield row, ("candidate",)
    for i, row in enumerate(fresh):
        yield row, ARMS if i % 2 == 0 else ARMS[::-1]


def collect(pack, prior, fresh, folder):
    folder.mkdir(mode=0o700)
    with Flash() as flash, ThreadPoolExecutor(max_workers=4) as workers:
        model = Research(flash)

        def send(item):
            row, arms = item
            request = public_request(row)
            for arm in arms:
                log = []
                try:
                    ask(pack, request, arm, log, model)
                finally:
                    with (folder / (row["id"] + "-" + arm + ".json")).open("x") as out:
                        print(json.dumps(log), file=out)

        for n, _ in enumerate(workers.map(send, tasks(prior, fresh)), 1):
            if n % 12 == 0:
                print(n, "questions complete", flush=True)


def trace(pack, lib, row, arm, log, saved=None):
    request = public_request(row)
    parsed = ask(pack, request, arm, log)
    if parsed is None:
        return dict(candidates=[], offered=[], failed=True)
    plan, kept = parsed
    if lib:
        pool = dialog.research(lib, request, plan, kept, 1)
        scope = pool.scope
        ranked = pool.candidates(lib)
    else:
        scope = dialog.Scope.model_validate(saved["scope"])
        ranked = describe(pack, pack.revision, saved["candidates"]).records
    keys = [r.key for r in ranked]
    require(len(set(keys)) == len(keys) <= 10, "Duplicate or excessive search results")
    require(
        not ranked or not (scope.conflict or (scope.unresolved and not scope.apps)), "Scope widened"
    )
    for key in keys:
        app = pack.apps[key]
        require(
            (not scope.apps or app in scope.apps)
            and (not scope.channels or channel_of(pack, key) in scope.channels)
            and (not scope.genres or pack.genres[app] in scope.genres),
            "Escaped enforced scope",
        )
    context = dialog.writer_input(request, [], plan.intent, kept, scope, None)
    offered = dialog.offer(pack, ranked, context)
    return dict(
        candidates=keys,
        offered=[r.key for r in offered],
        failed=False,
        scope=scope.model_dump(),
        intent=plan.intent,
        searches=plan.searches,
        titles=plan.titles,
        retained=plan.keep,
    )


def compare(row, original, candidate):
    item = {"id": row["id"], "style": row.get("style", "development")}
    for arm, value in zip(ARMS, (original, candidate), strict=True):
        ranks = value["candidates"]
        item[arm] = dict(
            rank=ranks.index(row["key"]) + 1 if row["key"] in ranks else 0,
            reached=row["key"] in value["offered"] if "offered" in value else None,
            failed=value["failed"],
        )
    return item


def count(items):
    result = {}
    hits = {}
    for arm in ARMS:
        rows = [v[arm] for v in items]
        hits[arm] = {v["id"] for v in items if 1 <= v[arm]["rank"] <= 5}
        result[arm] = dict(
            n=len(rows),
            **{f"top{k}": sum(1 <= r["rank"] <= k for r in rows) for k in (1, 5, 10)},
            failed=sum(r["failed"] for r in rows),
            reached=sum(r["reached"] for r in rows)
            if all(r["reached"] is not None for r in rows)
            else None,
        )
    result.update(
        gains=sorted(hits["candidate"] - hits["original"]),
        losses=sorted(hits["original"] - hits["candidate"]),
    )
    return result


def analyze(pack, lib, inputs, records):
    prior, fresh = inputs
    baseline = json.loads((AUDITS / "dialogue/retrieval.json").read_bytes())
    old = {r["id"]: r for r in baseline["rows"]}
    ordered = iter(records)
    results = []
    scores = []
    times = {a: [] for a in ARMS}
    usage = Counter()
    for row, arms in tasks(prior, fresh):
        name = row["id"]
        pair = {}
        if name in old:
            base = old[name]
            require(row["key"] == base["target"], "Changed original reference")
            pair["original"] = dict(
                candidates=base["rankings"]["scoped"], failed=base["scope"] is None
            )
        for arm in arms:
            entry = next(ordered)
            require(entry["id"] == name and entry["arm"] == arm, "Missing or reordered run")
            calls = entry["calls"]
            value = trace(pack, lib, row, arm, calls, entry.get("result"))
            written = dict(id=name, arm=arm, calls=calls, result=value)
            if "result" in entry:
                require(written == entry, "Changed plan, candidate order or writer selection")
            results.append(written)
            pair[arm] = value
            receipts = [Completion.model_validate(c) for c in calls]
            usage["requests"] += len(receipts)
            usage["peak_units"] += sum(charged(c) for c in receipts)
            usage["cached"] += sum(c.usage.prompt_cache_hit_tokens for c in receipts)
            usage["input"] += sum(c.usage.prompt_tokens for c in receipts)
            usage["output"] += sum(c.usage.completion_tokens for c in receipts)
            if name not in old:
                times[arm].append(sum(c.ms for c in receipts))
        scores.append(compare(row, pair["original"], pair["candidate"]))
    require(next(ordered, None) is None, "Unexpected runs")
    reused = count(scores[: len(prior)])
    new = scores[len(prior) :]
    held = count(new)
    delta = [s["candidate"]["top5"] - s["original"]["top5"] for s in (reused, held)]
    select = (
        min(delta) >= 0
        and max(delta) > 0
        and all(s["candidate"]["failed"] <= s["original"]["failed"] for s in (reused, held))
    )
    return results, dict(
        dataset=pack.revision,
        runs=digest(results),
        development=reused,
        independent=held,
        visibility={
            k: count([r for r in new if r["style"] == k]) for k in ("brief", "direct", "implicit")
        },
        fresh_median_ms={a: round(median(values), 2) for a, values in times.items()},
        usage=dict(usage, peak_cny=usage["peak_units"] / SCALE),
        eligible=select,
        scores=scores,
    )


def logs(prior, fresh, folder):
    for row, arms in tasks(prior, fresh):
        for arm in arms:
            calls = json.loads((folder / (row["id"] + "-" + arm + ".json")).read_bytes())
            yield dict(id=row["id"], arm=arm, calls=calls)


def verify(pack, lib=None):
    require(seal() == json.loads((DEST / "seal.json").read_bytes()), "Reference protocol changed")
    _, report = analyze(pack, lib, materials(pack), lines(DEST / "runs.jsonl"))
    require(report == json.loads((DEST / "summary.json").read_bytes()), "Reference score mismatch")
    return report


def write(path, value):
    with path.open("x") as f:
        print(json.dumps(value, indent=2), file=f)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    p = parser.add_mutually_exclusive_group()
    p.add_argument(
        "--live", type=Path, help="Seal inputs and run once to a fresh private directory"
    )
    p.add_argument("--score", type=Path, help="Read collected completions and run local searches")
    p.add_argument(
        "--database", action="store_true", help="Re-run all searches in the pinned index"
    )
    args = parser.parse_args()
    database = (
        open_library(Settings(), expanded=True) if args.score or args.database else nullcontext()
    )
    with database as lib:
        pack = lib.pack if lib else expanded_pack()
        if lib:
            require(
                lib.encoder and not lib.reviews and pack.revision == expanded_pack().revision,
                "Select the base vector edition",
            )
        if args.live:
            inputs = materials(pack)
            write(DEST / "seal.json", seal())
            collect(pack, *inputs, args.live)
            return
        if args.score:
            require(seal() == json.loads((DEST / "seal.json").read_bytes()), "Changed protocol")
            inputs = materials(pack)
            records, result = analyze(pack, lib, inputs, logs(*inputs, args.score))
            with (DEST / "runs.jsonl").open("x") as f:
                for item in records:
                    print(json.dumps(item, separators=(",", ":")), file=f)
            write(DEST / "summary.json", result)
        report = verify(pack, lib if args.database else None)
        print(json.dumps({k: v for k, v in report.items() if k != "scores"}, indent=2))


if __name__ == "__main__":
    main()
