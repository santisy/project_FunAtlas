"""Freeze an external game-design question set before either source is presented."""

from __future__ import annotations

import argparse
from pathlib import Path

from research.maker_workflows.architecture import overlap, roles
from research.maker_workflows.architecture.common import (
    GENRES,
    INDEX,
    check,
    digest,
    fingerprint,
    read,
    save,
)
from research.maker_workflows.architecture.envelopes import collect, issue
from research.maker_workflows.architecture.packet import root
from research.maker_workflows.architecture.requests import GENRE_NAMES, field, opaque
from research.maker_workflows.architecture.role_audit import packet
from research.maker_workflows.change_pairs import link

HERE = Path("research/maker_workflows/paired_search")
BASE = Path(".cache/work/paired_search")
ANNOUNCEMENTS = BASE / "updates.f32"
SEAL = BASE / "commitment.json"
AUTHOR = """Write original English questions from people designing games. For each row choose a realistic interaction in the assigned genre. Seek a concrete precedent from one game. Ask what adjustment a developer announced to that mechanic and what an individual player described about the same mechanic in the same game. A report about an interaction can be useful even if the played version is unknown. Avoid asking for proof of impact or demanding a particular outcome. Choose the topic, level of detail, language and player action yourself. Vary them across the twelve requests. Include common as well as less familiar decisions.
For the precedent rows seek only the change and account. For the prototype rows also ask for one proposed intervention and an observable test in your own original design. State a constraint for that design. Give no names, numbers of games, IDs, references, answers or special formatting. Use natural requests in 18 to 65 words each, no more than 540 characters. Do not include vertical bars or labels. You have no outside sources."""
FIELDS = [field("question", 18, 65, 540)]
KINDS = ("precedent", "prototype")


def binding():
    src = Path("src/funatlas/studio")
    files = [
        INDEX,
        ANNOUNCEMENTS,
        *(HERE / name for name in ("protocol.md", "design.py", "panels.py", "ratings.py")),
        *(src / f"case_{subject}.py" for subject in ("index", "catalog", "rank", "search")),
        *(src / name for name in ("token_search.py", "token_vectors.py")),
        *(
            link.HERE.parent / "architecture" / f"{name}.py"
            for name in ("role_audit", "observations")
        ),
    ]
    return dict(parent=link.verify(), files={str(p): fingerprint(p) for p in files})


def check_lock():
    stored = read(SEAL)
    check(stored == binding(), "Changed trial inputs")
    return digest(stored)


def seal():
    check(not (BASE / "authors.json").exists(), "Questions already issued")
    check(not (link.OUT / "assessment.json").exists(), "Link assessment already opened")
    check(
        not any(
            (root(t) / "delivery.json").exists()
            for name in link.SIDES
            for t in read(link.OUT / (name + ".json"))
        ),
        "Late seal",
    )
    save(SEAL, binding())
    print("Registered", check_lock())


def author_row(seed, i, genre, task):
    return dict(id=opaque(seed, "author", i, genre, task), genre=GENRE_NAMES[genre], request=task)


def authors():
    seed = check_lock()
    roster = {}
    for i in range(25):
        rows = [author_row(seed, i, g, k) for g in GENRES for k in KINDS]
        ticket = issue(
            [seed, "author", i], roles.ordered(seed, ["issuance", i], rows), AUTHOR, FIELDS
        )
        roster[ticket] = {
            author_row(seed, i, g, k)["id"]: dict(genre=g, task=k, author=i)
            for g in GENRES
            for k in KINDS
        }
    check(len(roster) == 25, "Author schedule")
    save(BASE / "authors.json", roster)
    print("Author packets", len(roster), digest(roster))


def gather():
    seed = check_lock()
    proof, tasks = {}, {}
    for ticket, mapping in read(BASE / "authors.json").items():
        proof[ticket] = packet("natural", ticket)
        spec = read(root(ticket) / "input/job.json")
        check(spec["brief"] == AUTHOR and spec["format"] == FIELDS, "Unexpected author settings")
        results = collect(ticket)
        for row in spec["items"]:
            q = row["id"]
            m = mapping[q]
            check(row == author_row(seed, m["author"], m["genre"], m["task"]), "Prompt differed")
            check(q not in tasks, "Duplicate question ID")
            tasks[q] = dict(**m, question=results[q]["question"])
    check(len(tasks) == 300 and len(proof) == 25, "Lost question")
    old = read(overlap.ARCHIVE)["hashes"]
    prior, _ = roles.tables()
    for t in prior.values():
        if t["question"]:
            key, tokens = overlap.hashes(t["question"])
            old[key] = tokens
    save(BASE / "questions.json", tasks)
    save(BASE / "author-proof.json", proof)
    save(BASE / "overlap.json", overlap.matches(tasks, old))
    save(
        BASE / "queries.json",
        {q: dict(genre=t["genre"], query=t["question"]) for q, t in tasks.items()},
    )
    print("Requests", len(tasks), digest(tasks))


if __name__ == "__main__":
    methods = dict(seal=seal, check=lambda: print(check_lock()), authors=authors, questions=gather)
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=methods)
    methods[ap.parse_args().step]()
