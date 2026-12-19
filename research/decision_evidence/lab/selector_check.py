"""Replay the opt-in tool against recorded requests. Never send, backfill or retry a miss."""

from __future__ import annotations

from collections import Counter
from contextlib import closing
from statistics import median
from time import perf_counter

from funatlas.flash import request_digest
from research.evidence_loop.meter import Tape

from ..author import TASKS
from ..common import WORK, check, digest, read, save
from ..meter import STORE
from ..transfer import full_select
from ..transfer.final_scores import REPLAY
from ..transfer.plan_search import POOLS
from .library import Released, Search
from .reader import PublicQuestion, Reader, make, public
from .session import Session

OUT = WORK / "lab/selector.json"


def offline(stage, body):
    check(stage == "decision-lab-reader", "Unexpected operation")
    path = STORE / "full-select" / request_digest(body)
    check(path.is_dir(), "No matching historical selection")
    tape = Tape(path, "full-select", None)
    result = tape.answer("turn", body)
    tape.complete()
    return result


def replay():
    tasks = read(TASKS)
    pools = read(POOLS)
    choices = read(full_select.SELECTIONS)
    discovery = read(REPLAY)["discovery"]
    cases, times, hosted = {}, [], []
    with closing(Released(hybrid=True)) as book:
        frozen = book.available()
        session = Session(book)
        reader = Reader(offline)
        for q, row in tasks.items():
            if row["status"] != "ok":
                cases[q] = dict(status="missing_brief")
                continue
            text = row["question"]
            if not public(text):
                cases[q] = dict(status="public_screen")
                continue
            if len(reader.results) >= 60:
                reader = Reader(offline)
            source = pools[q]["literal"]
            old = full_select.order(book.docs, text, source)
            filtered = [k for k in source if k in frozen]
            if len(filtered) != len(old):
                # The archive audit removed a previously visible note. No historic bill for this pool.
                now = book.search(Search(question=text, limit=16), frozen)
                check(filtered == [r.source.key for r in now.candidates], "Wrong screen")
                cases[q] = dict(status="changed_pool")
                continue
            body, order = make(book.docs, text, filtered)
            check(order == old, "Nomination order changed")
            ticket = request_digest(body)
            t = perf_counter()
            result = reader.review(session, PublicQuestion(public_question=text))
            times.append((perf_counter() - t) * 1000)
            check(not result.reuse and result.request == ticket, "Response identity mismatch")
            pick = result.source.source.key if result.source else None
            expected = choices[q]["literal"]
            check((result.status, pick) == (expected["state"], expected["key"]), "Choice changed")
            reply = offline("decision-lab-reader", body)
            hosted.append(reply.ms)
            cases[q] = dict(
                status=result.status,
                key=pick,
                request=ticket,
                items=len(filtered),
                peak_units=result.peak_cny_units,
                direct=discovery[q]["routes"]["review_literal"]["grade"] == "DD",
            )
    report = dict(
        counts=dict(Counter(r["status"] for r in cases.values())),
        matches=len(times),
        direct=sum(r.get("direct", False) for r in cases.values()),
        requests=digest(cases),
        cases=cases,
    )
    print(report["counts"], report["matches"], "DD", report["direct"], flush=True)
    print(
        "Warm lookup plus tape p50/p95",
        round(median(times), 2),
        round(sorted(times)[int(0.95 * len(times))], 2),
    )
    print(
        "Archived provider p50/p95",
        round(median(hosted), 2),
        round(sorted(hosted)[int(0.95 * len(hosted))], 2),
    )
    save(OUT, report)


if __name__ == "__main__":
    replay()
