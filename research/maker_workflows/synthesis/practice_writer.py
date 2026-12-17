"""One shared intent decision per question. The writer has no rubric and sees up to eight statements."""

import argparse
from collections import Counter

from funatlas.studio.snapshot import load

from . import writer_v2 as ra
from .answers import make_question
from .cohort import ROOT, immutable, read, require
from .meter import CAP, SCALE, obtain
from .practice import tasks


def intents(trial, *, live=False, ceiling=CAP):
    requests = {q: ra.classify(make_question(t).query) for q, t in trial.items()}
    replies = obtain("mode", requests, live=live, ceiling=ceiling)
    data = {}
    for q, r in replies.items():
        try:
            require(r.finish == "stop", "Incomplete intent")
            data[q] = ra.intent(r.content)
        except ValueError:
            data[q] = None
    print("Inferred", Counter(data.values()), flush=True)
    return data


def write(pack, windows, modes, trial, *, live=False, ceiling=CAP):
    requests = {
        (a, q): ra.body(pack, make_question(trial[q]), modes[q], rows)
        for a, lst in windows.items()
        for q, rows in lst.items()
        if modes[q] and rows
    }
    replies = obtain("draft", requests, live=live, ceiling=ceiling)
    output = {}
    for a, lst in windows.items():
        for q, keys in lst.items():
            r = replies.get((a, q))
            row = {"status": "empty" if not keys else "invalid", "keys": [], "draft": None}
            if r:
                row.update(ms=r.ms, receipt=r.input_sha256)
                try:
                    require(r.finish == "stop", "Incomplete draft")
                    draft, cited = ra.read(pack, modes[q], keys, r.content)
                except ValueError:
                    pass
                else:
                    row.update(
                        status="answered" if cited else "abstained",
                        keys=cited,
                        draft=dict(mode=modes[q], **draft.model_dump()),
                    )
            output.setdefault(a, {})[q] = row
        print(
            a,
            Counter(r["status"] for r in output[a].values()),
            Counter(len(r["keys"]) for r in output[a].values()),
        )
    return output


def run(live=False):
    trial = tasks()
    modes = intents(trial, live=live, ceiling=SCALE * 13 // 10)
    windows = read(ROOT / "pilot/paired-windows.json")
    answers = write(load().pack, windows, modes, trial, live=live, ceiling=SCALE * 13 // 10)
    immutable(ROOT / "pilot/typed-answers.json", answers)
    print(
        "Primary intent correct",
        sum(
            (modes[q] == "design") == (t["kind"] == "synthesis")
            and modes[q] in ("design", "contrast")
            for q, t in trial.items()
        ),
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true")
    run(**vars(ap.parse_args()))
