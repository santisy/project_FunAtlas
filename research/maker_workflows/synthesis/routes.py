"""Matched retrieval and answer pipelines. No rubric fields or scores cross the model boundary."""

from collections import Counter
from random import Random
from time import perf_counter

from funatlas.studio import evidence_roles as role
from funatlas.studio import research_answer as answer
from funatlas.studio import statement_index
from funatlas.studio.evidence_search import Finder
from funatlas.studio.revision_types import snapshot
from funatlas.studio.window_selection import anchored, compose

from .answers import make_question
from .cohort import ROOT, immutable, require
from .meter import CAP, obtain
from .pilot import opened, reference
from .plans import plans
from .select_dev import resolve


def inference(tasks, live, ceiling):
    requests = {q: role.classify(make_question(t).query) for q, t in tasks.items()}
    replies = obtain("goal", requests, live=live, ceiling=ceiling)
    result = {}
    for q, r in replies.items():
        try:
            require(r.finish == "stop", "Incomplete mode")
            result[q] = answer.intent(r.content)
        except ValueError:
            result[q] = None
    print("Task", Counter(result.values()), flush=True)
    return result


def windows(
    lib, tasks, modes, queries, live, ceiling, *, also_legacy=False, challenge=False, bound=False
):
    finder = Finder(lib, statement_index.load(ROOT / "notes.f32", lib.pack))
    state = snapshot(lib)
    data = {}
    elapsed = {}
    picks = {}
    original = {}
    for q, t in tasks.items():
        question = make_question(t)
        t0 = perf_counter()
        a = reference(lib, t)
        t1 = perf_counter()
        r = finder.find(question, state, queries[q])
        b = anchored(lib, question, r, state)
        require(a == b, "Original retrieval changed")
        t2 = perf_counter()
        require(r.lanes["context"][:8] == reference(lib, t, "semantic"), "Wrong semantic reference")
        elapsed[q] = {"reference": round((t1 - t0) * 1000, 3), "local": round((t2 - t1) * 1000, 3)}
        mode = modes[q] or "account"
        if r.pool:
            offered, body = role.selector(lib.pack, question, mode, r, challenge=challenge)
            picks[q] = body
            if also_legacy:
                from funatlas.studio.evidence_reader import selector

                pool, req = selector(lib.pack, question, r)
                original[q] = dict(result=r, offered=pool, body=req)
        else:
            offered = []
        data[q] = (r, a, offered)
    responses = obtain("sides", picks, live=live, ceiling=ceiling)
    if also_legacy:
        legacy = obtain(
            "pick", {q: it["body"] for q, it in original.items()}, live=live, ceiling=ceiling
        )
    traces = {}
    arms = {}
    for q, (r, a, offered) in data.items():
        mode = modes[q] or "account"
        try:
            require(q in responses and responses[q].finish == "stop", "No selection")
            left, right, gap = role.parse(
                offered, responses[q].content, pack=lib.pack if bound else None
            )
            status = "ok"
        except ValueError:
            left, right, gap = [], [], None
            status = "invalid" if offered else "empty"
        t3 = perf_counter()
        keys, added = (
            role.fill(finder, r, state, mode, offered, left, right, gap, a, queries[q])
            if offered
            else ([], [])
        )
        elapsed[q]["fill"] = round((perf_counter() - t3) * 1000, 3)
        traces[q] = dict(
            status=status, offered=offered, first=left, second=right, gap=gap, added=added
        )
        series = {
            "A": a,
            "S": r.lanes["context"],
            "B": r.contextual,
            "C": r.complementary,
            "D": r.viewpoints,
            "E": keys,
        }
        if also_legacy:
            old = resolve(finder, original[q], legacy[q])
            series["L"] = compose(lib.pack, r, old["selected"], old["added"], a)
        for label, items in series.items():
            arms.setdefault(label, {})[q] = items[:8]
    print(
        "Selection",
        Counter(t["status"] for t in traces.values()),
        "new sources",
        sum(bool(t["added"]) for t in traces.values()),
        flush=True,
    )
    return arms, traces, elapsed


def generate(pack, tasks, arms, modes, live, ceiling, *, attempts=2, challenge=False):
    output = {
        a: {
            q: dict(
                status="empty" if not keys else "invalid", keys=[], draft=None, receipts=[], ms=0.0
            )
            for q, keys in rows.items()
        }
        for a, rows in arms.items()
    }
    for attempt in range(attempts):
        work = {
            (a, q): role.writing(pack, make_question(tasks[q]), modes[q], keys, retry=bool(attempt))
            for a, rows in arms.items()
            for q, keys in rows.items()
            if modes[q] and keys and output[a][q]["status"] == "invalid"
        }
        if not work:
            break
        order = sorted(work)
        Random(702 + attempt).shuffle(order)
        replies = obtain("response", {k: work[k] for k in order}, live=live, ceiling=ceiling)
        for (a, q), reply in replies.items():
            entry = output[a][q]
            entry["receipts"].append(reply.input_sha256)
            entry["ms"] += reply.ms
            try:
                require(reply.finish == "stop", "Unfinished")
                parse = role.checked_draft if challenge else answer.read
                value, citations = parse(pack, modes[q], arms[a][q], reply.content)
            except ValueError:
                continue
            entry.update(
                status="answered" if citations else "abstained",
                keys=citations,
                draft=dict(mode=modes[q], **value.model_dump()),
            )
    for arm, rows in output.items():
        print(
            arm,
            Counter(x["status"] for x in rows.values()),
            "corrected attempts",
            sum(len(x["receipts"]) > 1 for x in rows.values()),
            flush=True,
        )
    return output


def run(
    folder,
    tasks,
    live=False,
    ceiling=CAP,
    *,
    wanted=None,
    also_legacy=False,
    challenge=False,
    bound=False,
):
    from .purpose import infer

    modes = infer(tasks, live, ceiling) if challenge else inference(tasks, live, ceiling)
    queries = plans(tasks, live=live, ceiling=ceiling)
    immutable(folder / "inference.json", modes)
    immutable(folder / "plans.json", {q: v.model_dump() if v else None for q, v in queries.items()})
    with opened() as lib:
        arms, traces, elapsed = windows(
            lib,
            tasks,
            modes,
            queries,
            live,
            ceiling,
            also_legacy=also_legacy,
            challenge=challenge,
            bound=bound,
        )
        immutable(folder / "windows.json", arms)
        immutable(folder / "selector.json", traces)
        if not (folder / "ms.json").exists():
            immutable(folder / "ms.json", elapsed)
        if wanted:
            arms = {k: v for k, v in arms.items() if k in wanted}
        answers = generate(lib.pack, tasks, arms, modes, live, ceiling, challenge=challenge)
        immutable(folder / "answers.json", answers)
