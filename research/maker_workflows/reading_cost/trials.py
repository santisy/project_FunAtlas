"""Later diagnostic on unchanged arms. Fix routes before answer writing or grading."""

from __future__ import annotations

import argparse
from pathlib import Path

from research.maker_workflows.architecture.common import check, digest, fingerprint, read, save
from research.maker_workflows.architecture.packet import root
from research.maker_workflows.interaction import reading_trial

from .policy import routes

HERE = Path("research/maker_workflows/reading_cost")
OUT = Path(".cache/work/reading_cost")
LOCK = OUT / "registration.json"
TRIAL = reading_trial.RUN


def pin():
    inputs = [HERE / f for f in ("__init__.py", "policy.py", "trials.py", "report.py", "rules.md")]
    inputs += [
        TRIAL / (name + ".json") for name in ("readers", "input", "conventional", "multivector")
    ]
    return dict(other=reading_trial.verify(), files={str(p): fingerprint(p) for p in inputs})


def verify():
    check(pin() == read(LOCK), "Budget test changed")
    return fingerprint(LOCK)


def setup():
    roster = read(TRIAL / "readers.json")
    check(not any((root(k) / "events.log").exists() for k in roster), "Read already started")
    save(LOCK, pin())
    print("Fixed decision rule", verify())


def route():
    check(not (TRIAL / "answers.json").exists(), "Answers already issued")
    verify()
    data = read(TRIAL / "selected.json")
    lists = reading_trial.slates()
    brief = {
        q: {
            k: {name: record[k][name] for name in ("keys", "valid", "ready")}
            for k in ("C24", "M24")
        }
        for q, record in data.items()
    }
    assignments = routes(read(TRIAL / "input.json"), brief, {k: lists[k] for k in ("C24", "M24")})
    check(len(assignments) == 444, "Missing experimental request")
    manifest = dict(assignment=assignments, source=digest(brief))
    save(OUT / "decisions.json", manifest)
    print("Frozen without outcome fields", len(assignments), digest(manifest))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=("setup", "check", "route"))
    args = parser.parse_args()
    if args.phase == "setup":
        setup()
    elif args.phase == "route":
        route()
    else:
        print(verify())
