"""Recover the exact assessed snapshot. Retain differences from seven later client edits."""

import argparse
from copy import deepcopy
from random import Random

from . import audit, transfer
from . import transfer_clients as tc
from . import transfer_scores as ts
from .cohort import fingerprint, immutable, read, require
from .seal import digest
from .transfer_mcp import SOURCES
from .transfer_plan import BASE, tasks

FIX = BASE / "revision"
FIRST = "4560d4f57b9c42c370952b4da515e005499cb775ebc2915e5865302d01ece6e3"
FINAL = "e3d83582ab342ff7bc99f477b2bd3311aecd8585a116a6bbb29e98fc02519ad7"


def read_proposals():
    transfer.check()
    saved = tc.CLIENTS / "proposals.json"
    require(
        digest(saved) == FIRST and digest(tc.CLIENTS / "batch12/proposals.tsv") == FINAL,
        "Proposal version changed",
    )
    initial = read(saved)
    source = read(SOURCES)
    ids = tc.assign(tasks(), source)
    final = deepcopy(initial)
    changed = {}
    for name, packet in ids.items():
        data = tc.read_table(tc.CLIENTS / name / "proposals.tsv", tc.HEADER, packet)
        for row in data:
            q, arm = packet[row["id"]]
            draft = tc.parse(row, len(source[q][arm]["records"]))
            if initial[arm][q] != draft:
                require(
                    name == "batch12"
                    and initial[arm][q]["cite"] == draft["cite"]
                    and q not in changed,
                    "Citations or assignment changed",
                )
                changed[q] = arm
                final[arm][q] = draft
    require(len(changed) == 7, "Changed sensitivity population")
    immutable(FIX / "delta.json", changed)
    immutable(FIX / "latest.json", final)
    require(len(read(BASE / "checked.json")) == 36, "First verify selected account IDs")
    review = tasks(review=True)
    metrics = ts.grade(review, initial)
    ts.report(review, metrics)
    return changed, final


def panels(changed, final):
    trial = {q: t for q, t in tasks(review=True).items() if q in changed}
    study_log = {}
    for study, text in tc.PANELS.items():
        visible = tc.view(trial, final, study)
        for reader in ("one", "two"):
            folder = FIX / study / reader
            rng = Random(fingerprint([study, reader, "sensitivity", sorted(changed)]))
            ids = {}
            data = []
            order = list(trial)
            rng.shuffle(order)
            for q in order:
                cases = list(visible[q].values())
                rng.shuffle(cases)
                responses = {}
                for record in cases:
                    key = f"p{len(ids) + 1:02}"
                    ids[key] = [q, record["arms"]]
                    responses[key] = record["visible"]
                data.append(
                    dict(
                        question=trial[q]["question"],
                        criterion=trial[q]["criterion"],
                        answers=responses,
                    )
                )
            immutable(folder / "panel.json", data)
            tc.write(folder / "rubric.txt", text)
            immutable(folder.parent / (reader + "-ids.json"), ids)
            study_log[study, reader] = (folder, ids)
    return study_log


def sensitivity(changed, final, layout):
    readings = read(BASE / "readings.json")
    replacement = deepcopy(readings)
    for (study, reader), (folder, ids) in layout.items():
        scores = ts.packet_grades(folder, ids, study)
        seen = set()
        for key, (q, arms) in ids.items():
            a = changed[q]
            if a in arms:
                require(q not in seen, "Duplicate change")
                seen.add(q)
                replacement[a][q][reader].update(scores[key])
        require(
            seen == {q for q, a in changed.items() if study == "advice" or final[a][q]["cite"]},
            "Missed change",
        )
    immutable(FIX / "readings.json", replacement)
    rows = {
        a: {q: audit.maker(pair) for q, pair in trials.items()} for a, trials in replacement.items()
    }
    out = audit.report(
        {q: dict(t, author=q[0]) for q, t in tasks().items() if q in rows["A"]},
        rows,
        ["AP", "UP", "BP"],
    )
    summary = out["overall"]
    old = read(BASE / "metrics.json")
    bounds = {}
    for x, y, m in (("A", "P", "grounded"), ("U", "P", "advice")):
        stable = sum(
            int(old[y][q][m]) - int(old[x][q][m]) for q in old[x] if changed.get(q) not in (x, y)
        )
        xchanged = [q for q, a in changed.items() if a == x]
        ychanged = [q for q, a in changed.items() if a == y]
        stable += sum(int(old[y][q][m]) for q in xchanged) - sum(
            int(old[x][q][m]) for q in ychanged
        )
        bounds[x + y] = [stable - len(xchanged), stable + len(ychanged)]
    summary["bounds"] = bounds
    immutable(FIX / "summary.json", summary)
    print(summary["counts"], bounds, summary["paired"]["AP"]["grounded"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--score", action="store_true")
    args = parser.parse_args()
    edits, later = read_proposals()
    views = panels(edits, later)
    if args.score:
        sensitivity(edits, later, views)
    else:
        print("Sent", len(edits), "edits to", len(views), "readers")
