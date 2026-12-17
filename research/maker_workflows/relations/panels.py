"""Mirror the reading trial with a protected 48-record prefix. No changes to earlier arms."""

import argparse

from research.maker_workflows.architecture import roles
from research.maker_workflows.architecture.common import check, digest, read, save
from research.maker_workflows.architecture.packet import root
from research.maker_workflows.architecture.role_audit import packet
from research.maker_workflows.interaction import reading_trial as tr

from .supplement import AREA, DOCS, verify


def cases():
    slate = read(AREA / "protected.json")
    spec = tr.cohort()
    notes = read(DOCS)
    check(set(slate) == set(spec), "Missing protected results")
    order = tr.verify()
    rows = {}
    for q, t in spec.items():
        shown = roles.ordered(order, ["candidates", q], slate[q])
        for field in ("document", "span"):
            check(len({notes[k][field] for k in shown}) == 96, "Different document count")
        labels = {f"{i:02}": k for i, k in enumerate(shown)}
        public = dict(
            question=t["query"],
            genre=roles.GENRE_NAMES[t["genre"]],
            reports={code: notes[k]["statement"] for code, k in labels.items()},
        )
        rows[q] = {"P96": dict(public=public, mapping=labels)}
    return rows


def readers():
    seed = verify()
    spec = tr.cohort()
    roster = {}
    rows = cases()
    for family in tr.SETS:
        selected = {q: item for q, item in rows.items() if spec[q]["family"] == family}
        brief = tr.BRIEF if family == "controls" else tr.OPEN
        roster.update(roles.deal(seed, family + "96", selected, 8, brief, tr.FIELDS))
    save(AREA / "readers.json", roster)
    print("Questions", len(rows), len(roster), digest(roster))


def checked(name, role, cohort):
    roster = read(AREA / (name + ".json"))
    proof = {}
    for ticket, index in roster.items():
        proof[ticket] = packet(role, ticket)
        job = read(root(ticket) / "input/job.json")
        check(len({q for q, _ in index.values()}) == len(index), "Duplicate item")
        for row in job["items"]:
            q, h = index[row["id"]]
            check(row == dict(id=row["id"], **cohort[q][h]["public"]), "Wrong projection")
    save(AREA / (name + "-proof.json"), proof)
    return roles.gather(roster, cohort)


def writers():
    seed = verify()
    rows = cases()
    reports = checked("readers", "writers", rows)
    choices = {}
    for q, t in reports.items():
        mapping = rows[q]["P96"]["mapping"]
        record = t["P96"]
        selected = record["picks"].split(",")
        valid = len(set(selected)) == len(selected) == 8 and set(selected) <= set(mapping)
        choices[q] = dict(
            P96=dict(
                keys=[mapping[k] for k in selected] if valid else [],
                valid=valid,
                ready=record["ready"],
                reason=record["reason"],
            )
        )
    save(AREA / "selected.json", choices)
    panels = tr.authoring(tr.verify(), choices)
    save(AREA / "panels.json", panels)
    roster = roles.deal(seed, "writing", panels, 27, roles.WRITER, roles.AUTHOR_FIELDS)
    save(AREA / "writers.json", roster)
    print("Writers", len(panels), len(roster), digest(roster))


def judges():
    seed = verify()
    panels = read(AREA / "panels.json")
    check(panels == tr.authoring(tr.verify(), read(AREA / "selected.json")), "Changed panels")
    answers = {}
    for q, options in checked("writers", "writers", panels).items():
        check(len(options) == 1, "One option")
        h, t = next(iter(options.items()))
        refs = {c: panels[q][h]["mapping"][c] for c in t["citations"].split(",") if c != "-"}
        check(len(set(refs.values())) == len(refs), "Duplicate citation")
        answers[q] = dict(P96=dict(text=t["response"], basis=t["basis"], refs=refs))
    save(AREA / "answers.json", answers)
    tasks = {q: dict(question=t["query"], genre=t["genre"]) for q, t in tr.cohort().items()}
    support = roles.evidence(tasks, answers, read(DOCS))
    save(AREA / "support.json", support)
    for side in ("left", "right"):
        tickets = roles.deal(
            seed, side + "-evidence", support, 60, roles.REVIEW, roles.JUDGE_FIELDS
        )
        save(AREA / (side + "-evidence.json"), tickets)
        print(side, len(support), len(tickets), digest(tickets))


def marks():
    verify()
    support = read(AREA / "support.json")
    for side in ("left", "right"):
        judged = checked(side + "-evidence", "evidence", support)
        ratings = {q: dict(P96=next(iter(choice.values()))) for q, choice in judged.items()}
        check(len(ratings) == 300 and all(len(x) == 1 for x in judged.values()), "Missing verdict")
        save(AREA / (side + "-ratings.json"), ratings)
        print(side, len(ratings), digest(ratings))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    actions = dict(readers=readers, writers=writers, judges=judges, marks=marks)
    p.add_argument("stage", choices=list(actions))
    actions[p.parse_args().stage]()
