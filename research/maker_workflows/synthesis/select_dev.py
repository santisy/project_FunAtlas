"""A first selector and recovery trial on the previously seen questions."""

import argparse
from collections import Counter

from funatlas.studio import evidence_reader as er
from funatlas.studio import statement_index
from funatlas.studio.evidence_search import Finder, Question
from funatlas.studio.revision_types import snapshot

from .archive_search import dev_plans
from .cohort import PAST, ROOT, development, immutable, read, require
from .meter import SCALE, obtain
from .pilot import opened


def prepare(finder, tasks, plans):
    reviews = snapshot(finder.lib)
    table = {}
    for q, t in tasks.items():
        req = Question(query=t["question"], genre=t["genre"])
        result = finder.find(req, reviews, plans.get(q))
        offered, body = er.selector(finder.lib.pack, req, result)
        table[q] = dict(question=req, result=result, offered=offered, body=body)
    return table


def resolve(finder, record, reply):
    source = record["offered"]
    try:
        require(reply.finish == "stop", "Incomplete")
        kept, gap = er.select(reply.content, source)
        status = "read"
    except ValueError:
        kept, gap = [], None
        status = "invalid"
    search = record["result"]
    keys, added = er.expand(finder, search, snapshot(finder.lib), source, kept, gap)
    return dict(status=status, selected=kept, gap=gap, offered=source, added=added, final=keys)


def trial(*, live=False):
    tasks = development()
    plans = dev_plans()
    original = read(ROOT / "pilot/proposed.json")
    marks = read(PAST / "exposure/score.json")["cases"]
    with opened() as lib:
        finder = Finder(lib, statement_index.load(ROOT / "notes.f32", lib.pack))
        table = prepare(finder, tasks, plans)
        for q, r in table.items():
            require(r["result"].pool == original[q]["pool"], "Changed candidate set")
        replies = obtain(
            "pick", {q: r["body"] for q, r in table.items()}, live=live, ceiling=SCALE * 7 // 10
        )
        folded = {q: resolve(finder, table[q], r) for q, r in replies.items()}
    immutable(ROOT / "pilot/selected.json", folded)
    print(
        Counter(r["status"] for r in folded.values()),
        "supplements",
        sum(bool(r["added"]) for r in folded.values()),
    )
    for lane in ("offered", "selected", "final"):
        known = sum(bool(set(marks[q]["accepted"]) & set(r[lane])) for q, r in folded.items())
        useful = sum(
            any("none" not in marks[q]["grades"].get(k, ["none"]) for k in r[lane])
            for q, r in folded.items()
        )
        print("Existing labels", lane, known, useful)
    print(
        "Missed",
        [
            (q, [k in r["offered"] for k in marks[q]["accepted"]])
            for q, r in folded.items()
            if marks[q]["accepted"] and not set(marks[q]["accepted"]) & set(r["final"])
        ],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    trial(**vars(parser.parse_args()))
