"""A separate sealed agent-reading experiment with no writes into the parent trial."""

from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path

from research.maker_workflows.architecture import roles
from research.maker_workflows.architecture.common import check, digest, fingerprint, read, save
from research.maker_workflows.architecture.packet import root
from research.maker_workflows.architecture.requests import HOME, field
from research.maker_workflows.architecture.role_audit import packet

from . import reserve
from .reading import BRIEF, DEV
from .room import AREA, DOCS, HERE, generate

LOCK = AREA / "conditions.json"
RUN = AREA / "blind"
ARMS = ("A", "C24", "C96", "M24", "M96")
SETS = ("controls", "natural")
FIELDS = [
    field("picks", pattern=r"[0-9]{2}(,[0-9]{2}){7}"),
    field("ready", pattern="[0-2]"),
    field("reason", 5, 24, 255),
]
OPEN = (
    BRIEF
    + """

A request for a single player's experience needs a single coherent report of the entire episode. For such a request put the best single report first, the closest alternative second, and assess readiness from the best single report. For a two-sided comparison look for two distinct accounts of the same interaction and assess the pair. Do not assume a matching account exists."""
)


def material():
    pins = read(HOME / "requests.json")
    check(all(fingerprint(HOME / k) == v for k, v in pins.items()), "Changed input")
    files = [
        HERE / "reading-plan.md",
        HERE / "reading.py",
        HERE / "wide.py",
        HERE / "room.py",
        HERE / "reading_trial.py",
        HERE / "reading_analysis.py",
        DEV / "scores.json",
        Path("src/funatlas/studio/investigation_service.py"),
        Path("research/maker_workflows/architecture/role_audit.py"),
    ]
    return dict(
        previous=reserve.verify(),
        inputs=digest(pins),
        files={str(k): fingerprint(k) for k in files},
    )


def verify():
    data = material()
    check(data == read(LOCK), "Change after registration")
    return digest(data)


def seal():
    check(not (HOME / "writers.json").exists() and not RUN.exists(), "Late registration")
    save(LOCK, material())
    print("Registered", verify())


def cohort():
    spec = {}
    for family in SETS:
        directory = HOME / family
        info = read(directory / "membership.json")
        raw = read(directory / "inputs.json")
        focus = read(directory / "focus.json")
        for q, t in info.items():
            if family == "natural" and t["kind"] not in ("personal", "contrast"):
                continue
            check(q in raw and q in focus and q not in spec, "No request or duplicate")
            spec[q] = dict(family=family, **t, query=raw[q]["query"])
    check(
        len(spec) == 444 and sum(t["family"] == "natural" for t in spec.values()) == 300, "Cohort"
    )
    return spec


def prepare():
    verify()
    spec = cohort()
    payload = {}
    for family in SETS:
        focus = read(HOME / family / "focus.json")
        for q, t in spec.items():
            if t["family"] == family:
                payload[q] = dict(
                    query=t["query"],
                    genre=t["genre"],
                    parts=focus[q]["parts"],
                    search=focus[q]["search"],
                )
    save(RUN / "input.json", payload)
    print("Unlabelled rows", len(payload), digest(payload), flush=True)
    generate(payload, RUN)
    verify()


def slates():
    data = {}
    for code, path in (("C", "conventional"), ("M", "multivector")):
        table = read(RUN / (path + ".json"))
        for size in (24, 96):
            data[code + str(size)] = {q: ks[:size] for q, ks in table.items()}
    return data


def reading_jobs(seed):
    spec = cohort()
    notes = read(DOCS)
    data = slates()
    check(all(set(t) == set(spec) for t in data.values()), "Unbalanced")
    for family in SETS:
        for size in (24, 96):
            batch = {}
            for q, t in spec.items():
                if t["family"] != family:
                    continue
                for code in ("C", "M"):
                    arm = code + str(size)
                    ordered = roles.ordered(seed, ["candidates", q], data[arm][q])
                    check(len(set(ordered)) == len(ordered) == size, "Improper slate")
                    for name in ("document", "span"):
                        check(len({notes[k][name] for k in ordered}) == size, "Duplicate record")
                    labels = {f"{i:02}": k for i, k in enumerate(ordered)}
                    outward = dict(
                        question=t["query"],
                        genre=roles.GENRE_NAMES[t["genre"]],
                        reports={n: notes[k]["statement"] for n, k in labels.items()},
                    )
                    batch.setdefault(q, {})[arm] = dict(public=outward, mapping=labels)
            yield family + str(size), batch, BRIEF if family == "controls" else OPEN


def sorters():
    seed = verify()
    roster = {}
    for name, batch, brief in reading_jobs(seed):
        cohort = {
            q: {k: dict(mapping=r["mapping"], shown=digest(r["public"])) for k, r in arms.items()}
            for q, arms in batch.items()
        }
        save(RUN / (name + ".json"), cohort)
        roster.update(roles.deal(seed, name, batch, 8, brief, FIELDS))
    save(RUN / "readers.json", roster)
    print("Reading tickets", len(roster), sum(map(len, roster.values())), digest(roster))


def baseline():
    requested = cohort()
    sets = {}
    for label in SETS:
        folder = HOME / label
        verify_path = read(folder / "verification.json")
        p = folder / "result/sources.json"
        check(
            verify_path["verified"] and verify_path["result"] == fingerprint(p),
            "Unverified parent window",
        )
        for q, t in read(p).items():
            if q in requested:
                keys = [] if "failed" in t else t["arms"]["A"]["keys"]
                seen = [] if "failed" in t else t["first"] + t["arms"]["A"]["additional"]["keys"]
                sets[q] = dict(keys=keys, seen=seen)
    check(set(sets) == set(requested), "Missing baseline")
    return sets


def checked(name, role, cohort):
    roster = read(RUN / (name + ".json"))
    proofs = {}
    for ticket, index in roster.items():
        proofs[ticket] = packet(role, ticket)
        job = read(root(ticket) / "input/job.json")
        check(len({q for q, _ in index.values()}) == len(index), "Duplicate task")
        for row in job["items"]:
            q, h = index[row["id"]]
            check(row == dict(id=row["id"], **cohort[q][h]["public"]), "Visibility")
    save(RUN / (name + "-audit.json"), proofs)
    return roles.gather(roster, cohort)


def assemble(seed):
    # Each family has separate 24 and 96 pools for the same questions.
    data = defaultdict(dict)
    for _, batch, _ in reading_jobs(seed):
        for q, arms in batch.items():
            data[q].update(arms)
    submitted = checked("readers", "writers", data)
    previous = baseline()
    result = {}
    for q, choices in submitted.items():
        result[q] = {"A": previous[q]}
        for arm, res in choices.items():
            labels = data[q][arm]["mapping"]
            selected = res["picks"].split(",")
            valid = len(set(selected)) == len(selected) == 8 and set(selected) <= set(labels)
            result[q][arm] = dict(
                keys=[labels[n] for n in selected] if valid else [],
                valid=valid,
                ready=res["ready"],
                reason=res["reason"],
            )
        check(set(result[q]) == set(ARMS), "Missing selections")
    save(RUN / "selected.json", result)
    return result


def authoring(seed, selected):
    notes = read(DOCS)
    spec = cohort()
    panels = {}
    for q, options in selected.items():
        t = spec[q]
        if t["family"] != "natural":
            continue
        panels[q] = {}
        for arm, res in options.items():
            ordered = roles.ordered(seed, ["presentation", q], res["keys"])
            mapping = {chr(j + 97): k for j, k in enumerate(ordered)}
            outward = dict(
                question=t["query"],
                genre=roles.GENRE_NAMES[t["genre"]],
                reports={c: notes[k]["statement"] for c, k in mapping.items()},
            )
            row = panels[q].setdefault(
                digest(outward), dict(public=outward, mapping=mapping, arms=[])
            )
            check(row["mapping"] == mapping, "Same displays with different ids")
            row["arms"].append(arm)
    return panels


def writers():
    seed = verify()
    panels = authoring(seed, assemble(seed))
    save(RUN / "panels.json", panels)
    roster = roles.deal(seed, "writing", panels, 27, roles.WRITER, roles.AUTHOR_FIELDS)
    save(RUN / "writers.json", roster)
    print("Writing tickets", len(roster), sum(map(len, roster.values())), digest(roster))


def judges():
    seed = verify()
    panels = read(RUN / "panels.json")
    check(panels == authoring(seed, read(RUN / "selected.json")), "Panel changed")
    written = checked("writers", "writers", panels)
    output = defaultdict(dict)
    for q, responses in written.items():
        for h, t in responses.items():
            p = panels[q][h]
            refs = {c: p["mapping"][c] for c in t["citations"].split(",") if c != "-"}
            check(len(set(refs.values())) == len(refs), "Citations")
            for arm in p["arms"]:
                output[q][arm] = dict(text=t["response"], basis=t["basis"], refs=refs)
        check(set(output[q]) == set(ARMS), "Unassigned method")
    save(RUN / "answers.json", output)
    tasks = {q: dict(question=t["query"], genre=t["genre"]) for q, t in cohort().items()}
    support = roles.evidence(tasks, output, read(DOCS))
    save(RUN / "support.json", support)
    for side in ("left", "right"):
        tickets = roles.deal(
            seed, side + "-evidence", support, 60, roles.REVIEW, roles.JUDGE_FIELDS
        )
        save(RUN / (side + "-evidence.json"), tickets)
        print("Evidence", side, len(tickets), sum(map(len, tickets.values())), digest(tickets))


def marks():
    verify()
    support = read(RUN / "support.json")
    for side in ("left", "right"):
        judged = checked(side + "-evidence", "evidence", support)
        rows = {}
        for q, panel in judged.items():
            rows[q] = {a: r for h, r in panel.items() for a in support[q][h]["arms"]}
            check(set(rows[q]) == set(ARMS), "Lost grade")
        save(RUN / (side + "-ratings.json"), rows)
        print("Ratings", side, len(rows), digest(rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    methods = dict(
        seal=seal,
        check=lambda: print(verify()),
        prepare=prepare,
        readers=sorters,
        writers=writers,
        judges=judges,
        marks=marks,
    )
    parser.add_argument("stage", choices=list(methods))
    methods[parser.parse_args().stage]()
