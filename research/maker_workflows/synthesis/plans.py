"""Collect question-only plans. Questions and rubrics are isolated all the way to the reader."""

import argparse

from funatlas.studio import research_plan as rp

from .cohort import ROOT, development, fingerprint, immutable, require
from .meter import CAP, SCALE, obtain


def plans(tasks, *, live=False, ceiling=CAP, strict=False):
    require(not any("criterion" in row for row in tasks.values()), "Criteria in search context")
    requests = {q: rp.request(v["question"], v["genre"]) for q, v in tasks.items()}
    replies = obtain("plan", requests, live=live, ceiling=ceiling)
    output = {}
    for q, reply in replies.items():
        try:
            require(reply.finish == "stop", "Incomplete plan")
            result = rp.parse(reply.content, strict=strict)
        except ValueError:
            print(q, "Plan unusable, fall back to full question")
            result = None
        output[q] = result
    print("Usable", sum(r is not None for r in output.values()), "of", len(tasks), flush=True)
    return output


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--pilot", action="store_true")
    args = ap.parse_args()
    tasks = development()
    if args.pilot:
        tasks = {q: v for q, v in list(tasks.items())[:6]}
    data = plans(
        tasks, live=args.live, ceiling=SCALE // 5 if args.pilot else SCALE // 2, strict=args.pilot
    )
    serial = {q: r.model_dump() if r else None for q, r in data.items()}
    immutable(ROOT / ("pilot/short-plans.json" if args.pilot else "pilot/plans.json"), serial)
    print(fingerprint(serial))
