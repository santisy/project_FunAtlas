"""Give every window the same short answer contract. Questions and published player statements only."""

import argparse
from collections import Counter
from typing import Any

from funatlas.studio.evidence_search import Question
from funatlas.studio.snapshot import load

from . import writer_v1 as er
from .cohort import ROOT, development, immutable, read, require
from .meter import CAP, SCALE, obtain
from .public_panel import lists


def make_question(task):
    require(set(task) == {"question", "genre", "kind"}, "Unexpected fields at the writer boundary")
    return Question(query=task["question"], genre=task["genre"])


def run(pack, arms, tasks, *, live=False, ceiling=CAP):
    requests = {}
    for arm, rows in arms.items():
        require(set(rows) == set(tasks), "Missing trial")
        for q, keys in rows.items():
            if not keys:
                continue
            requests[arm, q] = er.writer(pack, make_question(tasks[q]), keys)
    replies = obtain("write", requests, live=live, ceiling=ceiling)
    answers = {}
    for arm, rows in arms.items():
        output = {}
        for q, keys in rows.items():
            reply = replies.get((arm, q))
            outcome: dict[str, Any] = {
                "status": "empty" if reply is None else "invalid",
                "keys": [],
                "draft": None,
            }
            if reply is not None:
                outcome.update(ms=reply.ms, receipt=reply.input_sha256)
                try:
                    require(reply.finish == "stop", "Truncated")
                    draft, cited = er.resolve(pack, keys, reply.content)
                except ValueError:
                    pass
                else:
                    outcome.update(
                        draft=draft.model_dump(),
                        keys=cited,
                        status="answered" if cited else "abstained",
                    )
            output[q] = outcome
        print(
            "Answer",
            arm,
            Counter(
                (r["status"], r["draft"]["mode"] if r["draft"] else None) for r in output.values()
            ),
            flush=True,
        )
        answers[arm] = output
    return answers


def pilot(*, live=False):
    pack = load().pack
    tasks = development()
    arms = {a: body for a, body in lists().items() if a in ("A", "S", "E", "E0")}
    answers = run(pack, arms, tasks, live=live, ceiling=SCALE)
    immutable(ROOT / "pilot/answers.json", answers)


def report_dev():
    controls = read(ROOT / "pilot/broader.json")
    answers = read(ROOT / "pilot/answers.json")
    summary = {}
    for arm, out in answers.items():
        score = Counter()
        misses = []
        for q, r in out.items():
            marks = controls[arm][q]
            direct = bool(set(marks["direct"]) & set(r["keys"]))
            useful = bool(set(marks["useful"]) & set(r["keys"]))
            gap = bool(r["draft"] and r["draft"]["missing"])
            score.update(
                direct=direct,
                useful=useful,
                direct_no_gap=direct and not gap,
                partial_no_gap=not direct and bool(r["keys"]) and not gap,
                spurious=bool(r["keys"]) and not useful,
            )
            if marks["direct"] and not direct:
                misses.append(q)
        print(arm, score, misses)
        summary[arm] = dict(counts=score, misses=misses)
    immutable(ROOT / "pilot/answer-metrics.json", summary)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--score", action="store_true")
    options = ap.parse_args()
    if options.score:
        report_dev()
    else:
        pilot(live=options.live)
