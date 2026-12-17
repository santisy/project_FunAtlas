"""Small development study for questions requiring two independent records."""

import argparse
import csv
from hashlib import sha256

from funatlas.studio import statement_index
from funatlas.studio.evidence_search import Finder
from funatlas.studio.revision_types import snapshot
from funatlas.studio.window_selection import anchored, compose

from .answers import run as write
from .cohort import ROOT, immutable, require
from .meter import SCALE, obtain
from .pilot import opened, reference
from .plans import plans
from .select_dev import prepare, resolve


def tasks():
    path = ROOT / "pilot/paired.tsv"
    require(
        sha256(path.read_bytes()).hexdigest()
        == "4c424586ac070a81195e303c09c46c643076133657b02663ecfe938f0bf1480f",
        "Changed practice set",
    )
    with path.open() as f:
        return {
            f"d{i:02}": {k: row[k] for k in ("genre", "kind", "question")}
            for i, row in enumerate(csv.DictReader(f, delimiter="\t"), 1)
        }


def run(*, live=False):
    trial = tasks()
    budget = 135 * SCALE // 100
    queries = plans(trial, live=live, ceiling=budget)
    with opened() as lib:
        finder = Finder(lib, statement_index.load(ROOT / "notes.f32", lib.pack))
        table = prepare(finder, trial, queries)
        calls = obtain("pick", {q: t["body"] for q, t in table.items()}, live=live, ceiling=budget)
        windows = {}
        details = {}
        for q, record in table.items():
            r = record["result"]
            selected = resolve(finder, record, calls[q])
            a = reference(lib, trial[q])
            require(anchored(lib, record["question"], r, snapshot(lib)) == a, "Anchor mismatch")
            proposed = compose(lib.pack, r, selected["selected"], selected["added"], a)
            details[q] = selected
            for method, keys in (
                ("A", a),
                ("S", r.lanes["context"]),
                ("B", r.contextual),
                ("C", r.complementary),
                ("D", r.viewpoints),
                ("E", proposed),
            ):
                windows.setdefault(method, {})[q] = keys[:8]
        immutable(ROOT / "pilot/paired-windows.json", windows)
        immutable(ROOT / "pilot/paired-select.json", details)
        results = write(lib.pack, windows, trial, live=live, ceiling=budget)
        immutable(ROOT / "pilot/paired-answers.json", results)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true")
    run(**vars(ap.parse_args()))
