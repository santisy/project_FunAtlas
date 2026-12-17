"""A development intervention solely on the second response. No new initial proposal."""

import argparse
from contextlib import ExitStack

from funatlas.flash import Completion, Flash, request_digest
from funatlas.studio import snapshot
from funatlas.studio.continuity import remember, restore
from funatlas.studio.design_dialogue import writer_input
from funatlas.studio.engine import Advice, Request
from funatlas.studio.source_review import interpret
from research.evidence_loop.meter import Tape, exclusive

from . import sessions
from .bench import HERE, ROOT, read
from .meter import EngineMeter
from .panels import fingerprint, score
from .prompt_seal import ORDER, digest
from .replication import save
from .revision_writer import revise

NAME = "correction"
FOLDER = ROOT / NAME
PRIOR = ROOT / "replicate"
LOCK = HERE / "correction-lock.json"


def signature():
    return {
        str(p): digest(p.read_bytes())
        for p in (
            HERE / "correction-plan.md",
            HERE / "correction.py",
            HERE / "revision_writer.py",
            HERE / "bridge-lock.json",
            HERE / "replication-lock.json",
            PRIOR / "results.json",
            PRIOR / "tasks.json",
        )
    }


def inputs():
    tasks = read(PRIOR / "tasks.json")
    data = read(PRIOR / "results.json")
    groups = [[], []]
    for q, row in tasks.items():
        if row["kind"] == "design":
            i = ORDER.index(row["genre"])
            groups[(i + int(q[0] == "w")) % 2].append(q)
    for group in groups:
        group.sort(key=lambda q: ORDER.index(tasks[q]["genre"]))
        if tuple(tasks[q]["genre"] for q in group) != ORDER:
            raise ValueError("Unbalanced crossover")
    items = {q: tasks[q] for group in groups for q in group}
    return items, data, groups


def context(pack, q, item, base):
    request, follow = sessions.requests(item)
    del request["new_project"]
    original = Request.model_validate(request)
    latest = Request.model_validate(follow)
    initial, later = [Advice.model_validate(t["result"]) for t in base["turns"]]
    history = [remember(original, initial)]
    if later.turn != 2 or later.grounding.intent != "design" or later.calculation:
        raise ValueError("Unexpected design pair")
    prior = [
        read(p) for p in sorted((ROOT / "calls" / "replicate" / q / "published").glob("*.json"))
    ]
    checks = [v["reply"] for v in prior if v["label"].endswith("-understand")]
    used = []

    def replay(stage, body):
        reply = Completion.model_validate(checks[len(used)])
        if (
            stage != "understand"
            or request_digest(body) != reply.input_sha256
            or reply.input_sha256 != later.receipts[len(used)].input_sha256
            or reply.finish != "stop"
        ):
            raise ValueError("Different history or planner input")
        used.append(reply.input_sha256)
        return reply

    plan, kept = interpret(replay, [], latest, history, pack)
    if len(used) != len(checks) or kept != later.context or plan.intent != "design":
        raise ValueError("The planning intervention changed the maker's context")
    data = writer_input(latest, history, plan.intent, kept, later.grounding.scope, None)
    restore(data, latest, history)
    if (
        data["game"] != item["brief"]
        or data["playtest"] != item["observation"]
        or data["previous_suggestion"] != initial.answer[:650]
    ):
        raise ValueError("Changed proposal or observations")
    return data


def run(items, bases, hosted=False, check=False):
    pack = snapshot.load().pack
    jobs = {q: context(pack, q, r, bases[q]["published"]) for q, r in items.items()}
    FOLDER.mkdir(exist_ok=True)
    save(FOLDER / "inputs.json", jobs)
    print("Reconstructed", len(jobs), fingerprint(jobs), flush=True)
    if check:
        return
    answers = {}
    with ExitStack() as stack:
        meter = EngineMeter(stack.enter_context(Flash())) if hosted else None
        for q, job in jobs.items():
            orig = bases[q]["published"]
            receipts = []
            tape = Tape(ROOT / "calls" / NAME / q, f"{NAME}-{q}", meter)
            try:
                result = revise(tape, receipts, job).model_dump(mode="json")
            except RuntimeError as exc:
                if str(exc) != "Flash returned an invalid answer. No turn was saved.":
                    raise
                result = None
            tape.complete()
            if [r.input_sha256 for r in receipts] != [
                r["reply"]["input_sha256"] for r in tape.calls
            ]:
                raise ValueError("Missing receipt")
            latest = dict(
                result=result,
                receipts=[r.model_dump(mode="json") for r in receipts],
                error=None if result else "invalid_response",
                model_ms=sum(r.ms for r in receipts),
            )
            row = dict(
                published=orig,
                revision=dict(
                    turns=[orig["turns"][0], latest], cost=tape.cost, calls=len(receipts)
                ),
            )
            save(FOLDER / f"{q}.json", row)
            print(q, len(receipts), round(tape.cost / 1e8, 6), latest["error"], flush=True)
            answers[q] = row
    save(FOLDER / "results.json", answers)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=("lock", "check", "run", "panel", "score"))
    ap.add_argument("--hosted", action="store_true")
    args = ap.parse_args()
    if args.command == "lock":
        exclusive(LOCK, signature())
    elif read(LOCK) != signature():
        raise ValueError("Different treatment")
    else:
        tasks, base, groups = inputs()
        panel = ROOT / "correction-followup"
        if args.command == "score":
            grades = score(panel, "followup")
            for group in groups:
                print(
                    group,
                    {
                        a: sum(grades[q][a]["complete"] for q in group)
                        for a in ("published", "revision")
                    },
                )
        elif args.command == "panel":
            sessions.panel(panel, read(FOLDER / "results.json"), tasks, "followup", 1)
        else:
            run(tasks, base, args.hosted, args.command == "check")
