"""Can a client get the exact same results from the new application path?

No keys, provider, interpreter service or grader. Compare ordered report IDs, original
statement text, exposure size and provider request signatures. Retain failed requests.
"""

import argparse
from collections import Counter
from time import perf_counter

from funatlas.flash import Completion, request_digest
from funatlas.studio.investigation_service import Focus, Need, Request, investigate

from .accounting import STORE
from .commit import verify
from .common import BASE, check, digest, read, save
from .requests import FAMILIES, HOME
from .resources import quantities
from .trial import ED, NAMES, opened


def replay(stage, body):
    key = request_digest(body)
    s = stage.removeprefix("investigate-")
    check(s in ("select", "read", "plan"), "Unplanned stage")
    recorded = STORE / s / key / "00.json"
    check(recorded.is_file(), "No receipt for this exact request")
    return Completion.model_validate(read(recorded)["reply"])


def client(plan):
    a = plan["parts"]
    b = plan["search"]
    count = 1 if plan["mode"] == "account" else 2
    check(1 <= len(a) <= count and 1 <= len(b) <= count, "Conflicting plan")
    return Focus(
        mode=plan["mode"],
        needs=[Need(clause=a[j % len(a)], alternate=b[j % len(b)]) for j in range(count)],
    )


def run(label):
    verify()
    legacy = label == "development"
    root = (BASE / "dev/full") if legacy else HOME / label
    expected = read(root / ("compare" if legacy else "result") / "sources.json")
    questions = read(root / "inputs.json")
    check(set(expected) == set(questions), "Unmatched requests")
    focus = {} if legacy else read(root / "focus.json")
    receipts = {}
    lengths = {k: [] for k in NAMES}
    errors = Counter()
    print("Service replay", label, len(questions), flush=True)
    with opened(ED) as (finder, shelf):
        for i, (q, source) in enumerate(questions.items(), 1):
            spec = Request(**source, focus=None if legacy else client(focus[q]))
            target = expected[q]
            receipts[q] = {}
            for a, method in NAMES.items():
                t0 = perf_counter()
                try:
                    reply = investigate(finder, spec, call=replay, route=method, shelf=shelf)
                except ValueError as exc:
                    check(
                        "failed" in target and digest(str(exc)) == target["failed"], "Failure drift"
                    )
                    errors[a] += 1
                    receipts[q][a] = dict(failed=target["failed"])
                    continue
                lengths[a].append(round(1000 * (perf_counter() - t0), 3))
                exp = target["arms"][a]
                ev = reply.evidence
                keys = [r.key for r in ev.observations]
                check(keys == exp["keys"], "Display drift")
                check(ev.inspect_evidence and ev.inspect_evidence.keys == keys, "Inspection drift")
                for obs in ev.observations:
                    check(finder.lib.pack.notes[obs.key].statement == obs.statement, "Source drift")
                check(
                    len(target["first"]) + len(exp["additional"]["keys"])
                    == ev.inspected_by_selector,
                    "Read drift",
                )
                signatures = [r.input_sha256 for r in ev.receipts]
                check(
                    signatures
                    == [
                        k for k in [target["receipt"], target["inspection"], exp["selection"]] if k
                    ],
                    "Request drift",
                )
                check(reply.second_search == exp["additional"]["queries"], "Query drift")
                receipts[q][a] = dict(
                    results=digest(keys), calls=digest(signatures), count=len(keys)
                )
            if i % 24 == 0:
                print("Checked", i, flush=True)
    home = BASE / "interface" / label
    save(home / "checks.json", receipts)
    if not (home / "latency.json").exists():
        save(home / "latency.json", lengths)
    print("Signature", len(receipts) * len(NAMES), digest(receipts), errors)
    print(
        "Unshared local execution with tape reads", {a: quantities(v) for a, v in lengths.items()}
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("label", choices=["development", *FAMILIES, "all"])
    arg = p.parse_args().label
    for label in FAMILIES if arg == "all" else (arg,):
        run(label)
