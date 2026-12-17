"""Lock and replay a new prefix policy. No answer, target, or judge data enter ranking."""

import argparse
from pathlib import Path

from research.maker_workflows.architecture.common import check, digest, fingerprint, read, save
from research.maker_workflows.architecture.requests import HOME
from research.maker_workflows.interaction import reading_trial as tr

from .retrieve import AREA, DOCS, LAB, run
from .suffix import combine

HERE = Path("research/maker_workflows/relations")
LOCK = AREA / "supplement.json"


def inventory():
    names = (
        "retrieve.py",
        "suffix.py",
        "score.py",
        "walk.py",
        "supplement.py",
        "panels.py",
        "findings.py",
        "supplement.md",
        "method.md",
    )
    paths = [HERE / s for s in names]
    for label in ("full", "client"):
        paths.extend(AREA / label / p for p in ("scores.json", "protected.json", "slates.json"))
    paths.extend(tr.RUN / p for p in ("input.json", "multivector.json"))
    return dict(parent=tr.verify(), files={str(p): fingerprint(p) for p in paths})


def verify():
    check(read(LOCK) == inventory(), "Policy changed")
    return fingerprint(LOCK)


def seal():
    check(
        not (HOME / "answers.json").exists() and not (AREA / "extra").exists(), "Late registration"
    )
    save(LOCK, inventory())
    print(verify())


def prepare():
    verify()
    spec = read(tr.RUN / "input.json")
    check(
        len(spec) == 444
        and all(set(r) == {"genre", "query", "parts", "search"} for r in spec.values()),
        "Invalid input",
    )
    save(LAB / "extra/requests.json", spec)
    run("extra")
    slates = read(AREA / "extra/slates.json")
    original = read(tr.RUN / "multivector.json")
    check(
        set(slates) == set(original) == set(spec)
        and all(slates[k]["base"] == r for k, r in original.items()),
        "Different reference",
    )
    notes = read(DOCS)
    output = {k: combine(slates[k], notes, 96, "page", 2) for k in spec}
    check(
        all(len(order) == 96 and order[:48] == original[q][:48] for q, order in output.items()),
        "Incorrect suffix",
    )
    save(AREA / "protected.json", output)
    print("Candidate slates", len(output), digest(output), verify())


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("stage", choices=["seal", "check", "prepare"])
    options = dict(seal=seal, check=lambda: print(verify()), prepare=prepare)
    options[p.parse_args().stage]()
