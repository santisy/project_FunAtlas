"""Adjudicate pre-generation sufficiency separately from answer correctness."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from research.maker_workflows.architecture import roles
from research.maker_workflows.architecture.common import (
    GENRES,
    check,
    digest,
    fingerprint,
    read,
    save,
)
from research.maker_workflows.architecture.packet import root
from research.maker_workflows.architecture.requests import GENRE_NAMES, HOME
from research.maker_workflows.architecture.role_audit import packet
from research.maker_workflows.interaction import reading_trial as tr
from research.maker_workflows.witness_audit import verification as independent

from .rules import ARMS, STRATEGIES, rules, summarize

HERE = Path("research/maker_workflows/readiness")
OUT = Path(".cache/work/readiness")
LOCK = OUT / "policy.json"
SIDES = ("one", "two")
BRIEF = (
    independent.RUBRIC
    + """
Examine the two reports independently of any search ranking. Both have equal standing. One coherent account must cover the requested episode when one person's experience is sought. In that case the other can be irrelevant. If two experiences are requested both must qualify. For enough return 1 when the material meets every experience requirement, otherwise 0. Only evaluate coverage of the player evidence, ignoring any additional request for a hypothetical explanation or proposal. State the decisive observation or missing detail in 5 to 23 English words. No additional fields or vertical bars."""
)


def material():
    return dict(
        other=independent.verify(),
        study=tr.verify(),
        files={name: fingerprint(HERE / name) for name in ("audit.py", "rules.py", "protocol.md")},
    )


def verify():
    check(read(LOCK) == material(), "Readiness check changed")
    return fingerprint(LOCK)


def seal():
    check(not (HOME / "left-evidence-ratings.json").exists(), "Main results already available")
    check(
        not any((root(k) / "events.log").exists() for k in read(tr.RUN / "readers.json")),
        "Reading underway",
    )
    save(LOCK, material())
    print("Bound", verify())


def allocate():
    seed = verify()
    cohort = tr.cohort()
    data = read(tr.RUN / "selected.json")
    check(set(data) == set(cohort), "Missing selection")
    policies, prefixes = {}, {}
    for q, results in data.items():
        inputs = {a: {k: results[a][k] for k in ("keys", "valid", "ready")} for a in ARMS}
        policies[q] = rules(inputs)
        prefixes[q] = {a: sorted(inputs[a]["keys"][:2]) for a in ARMS}
    save(
        OUT / "decisions.json",
        dict(rule=seed, signals=policies, inputs=digest(data), prefixes=prefixes),
    )
    return seed, cohort, policies, prefixes


def project(cases, prefixes, side, seed):
    notes = read(tr.DOCS)
    rows = {}
    for q, records in prefixes.items():
        for pair in records.values():
            if not pair:
                continue
            check(
                len(pair) == len(set(pair)) == 2
                and all(notes[k]["genre"] == cases[q]["genre"] for k in pair),
                "Bad exposure",
            )
            check(
                all(len({notes[k][f] for k in pair}) == 2 for f in ("document", "span")),
                "Duplicate report",
            )
            h = digest(pair)
            order = roles.ordered(seed, [q, side, h], pair)
            public = dict(
                genre=GENRE_NAMES[cases[q]["genre"]],
                question=cases[q]["query"],
                reports={c: notes[k]["statement"] for c, k in zip("ab", order, strict=True)},
            )
            rows.setdefault(q, {})[h] = dict(public=public)
    return rows


def issue():
    check(not (tr.RUN / "answers.json").exists(), "Answers available")
    seed, cohort, _, prefixes = allocate()
    for side in SIDES:
        rows = project(cohort, prefixes, side, seed)
        cards = roles.deal(seed, "readiness-" + side, rows, 48, BRIEF, independent.DECISIONS)
        save(OUT / (side + ".json"), cards)
        print(side, len(cards), sum(map(len, cards.values())), digest(cards))


def votes(side, expected):
    roster = read(OUT / (side + ".json"))
    proof = {}
    for key, assignment in roster.items():
        spec = read(root(key) / "input/job.json")
        check(
            spec["brief"] == BRIEF and spec["format"] == independent.DECISIONS, "Different rubric"
        )
        check(len({q for q, _ in assignment.values()}) == len(assignment), "Repeated question")
        for row in spec["items"]:
            q, j = assignment[row["id"]]
            check(row == dict(id=row["id"], **expected[q][j]["public"]), "Different row")
        proof[key] = packet("writers", key)
    save(OUT / (side + "-proof.json"), proof)
    return roles.gather(roster, expected)


def score():
    check((OUT / "decisions.json").exists(), "Unbound decisions")
    report = read(tr.AREA / "scores.json")
    seed, cohort, policies, prefixes = allocate()
    check(report["pin"] == tr.verify(), "Changed reading trial")
    done = [votes(side, project(cohort, prefixes, side, seed)) for side in SIDES]
    records = {}
    for q, signals in policies.items():
        row = {}
        family = cohort[q]["family"]
        scores = report["report"][family]["rows"][q]
        for policy in STRATEGIES:
            arm = policy.split()[0]
            keys = prefixes[q][arm]
            valid = bool(keys)
            check(valid != scores[arm]["invalid"], "Unmatched selection")
            values = [valid and s[q][digest(keys)]["enough"] == "1" for s in done]
            # On controls the last two fields count both original targets in eight.
            outcome = scores[arm]["complete" if family == "natural" else "both"]
            row[policy] = [cohort[q]["author"], valid, signals[policy], *values, outcome]
        records[q] = row
    save(OUT / "paired.json", records)
    summary = {}
    for family in ("natural", "controls"):
        ids = [q for q, t in cohort.items() if t["family"] == family]
        check(len(ids) == (300 if family == "natural" else 144), "Population")
        tables = {"all": ids}
        for key in ("genre", "kind"):
            for z in sorted({cohort[q][key] for q in ids}):
                tables[key + "/" + z] = [q for q in ids if cohort[q][key] == z]
        check(all("genre/" + g in tables for g in GENRES), "Missing genre")
        summary[family] = {}
        for group, part in tables.items():
            by_arm = {}
            for policy in STRATEGIES:
                ci = family == "natural" and group == "all"
                result = summarize([records[q][policy] for q in part], interval=ci)
                if ci and policy not in ("M96 ready", "M96 overlap", "M96 agreement"):
                    del result["candidate"]
                by_arm[policy] = result
            summary[family][group] = by_arm
        print(family, Counter(v["signalled"] for v in summary[family]["all"].values()))
    save(OUT / "summary.json", summary)
    print("Readiness", digest(summary))


if __name__ == "__main__":
    actions = {"seal": seal, "check": lambda: print(verify()), "issue": issue, "score": score}
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=list(actions))
    actions[parser.parse_args().action]()
