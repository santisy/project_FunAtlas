"""Check whether explicit per-candidate assessment improves claim selection on the development set."""

import argparse
from collections import Counter

from funatlas.studio.snapshot import load

from . import account_match as am
from .answers import make_question
from .cohort import ROOT, development, immutable, read, require
from .meter import SCALE, obtain
from .public_panel import lists


def run(live=False):
    pack = load().pack
    cases = development()
    windows = lists()
    labels = read(ROOT / "pilot/broader.json")
    requests = {
        (arm, q): am.body(pack, make_question(cases[q]), keys)
        for arm in ("A", "S", "E")
        for q, keys in windows[arm].items()
    }
    replies = obtain("match", requests, live=live, ceiling=SCALE)
    result = {}
    counts = {}
    for (arm, q), reply in replies.items():
        outcome = {"status": "invalid"}
        try:
            require(reply.finish == "stop", "incomplete")
            draft, cited = am.resolve(reply.content, windows[arm][q])
        except ValueError:
            pass
        else:
            grade = labels[arm][q]
            bucket = (
                (
                    "direct"
                    if cited[0] in grade["direct"]
                    else "partial"
                    if cited[0] in grade["useful"]
                    else "unrelated"
                )
                if cited
                else "abstain"
            )
            outcome = dict(status=bucket, keys=cited, draft=draft.model_dump())
        counts.setdefault(arm, Counter())[
            (outcome["status"], bool(outcome.get("draft", {}).get("missing")))
        ] += 1
        result.setdefault(arm, {})[q] = outcome
    immutable(ROOT / "pilot/classified.json", result)
    for a, ct in counts.items():
        print(a, dict(ct))


if __name__ == "__main__":
    arg = argparse.ArgumentParser()
    arg.add_argument("--live", action="store_true")
    run(**vars(arg.parse_args()))
