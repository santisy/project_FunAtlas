"""Balanced client panels. Never give a writer the underlying target record, ranks or interventions."""

import argparse
import asyncio
from collections import Counter
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from funatlas.studio.snapshot import load

from . import audit, judging, mapping_scores
from .cohort import ROOT, fingerprint, immutable, read, require
from .maker import PROMPT
from .mapping_draw import BASE, cases
from .mapping_search import BLIND, connect, lock
from .paired_clients import parse
from .release_data import visible
from .transfer_clients import read_table, write
from .transfer_mcp import checked, fields

DIRECTORY = BASE / "maker"
GRADES = BASE / "judge"
GROUPS = 4
SPLITS = 4
NOTICE = """All the questions in this packet ask about two separate experiences for a design. Treat each as a design synthesis with a brief change and check, even when the question is phrased as a comparison. When relevant put the observations in the order of the two requests. Never force a second citation if there is no support."""


def packet_ids(tasks, rows):
    order = sorted(tasks)
    rng = Random(fingerprint(["maker", order, "evidence-map"]))
    rng.shuffle(order)
    listing = {}
    for j in range(GROUPS):
        for step in range(len(BLIND)):
            group = f"group{len(listing) + 1:02}"
            slots = {}
            items = [(q, BLIND[(i + step) % len(BLIND)]) for i, q in enumerate(order[j::GROUPS])]
            rng.shuffle(items)
            for q, a in items:
                keys = rows[q][a]["keys"][:]
                rng.shuffle(keys)
                slots[f"p{len(slots) + 1:02}"] = [q, a, keys]
            listing[group] = slots
    require(
        Counter((q, a) for group in listing.values() for q, a, _ in group.values())
        == Counter((q, a) for q in order for a in BLIND),
        "Repeated trial",
    )
    return listing


def issue():
    lock()
    tasks = cases()
    rows = read(BASE / "source.json")
    require(read(BASE / "validated.json")["rows"] == fingerprint(rows), "Recheck sources")
    groups = packet_ids(tasks, rows)
    pack = load().pack
    for name, group in groups.items():
        folder = DIRECTORY / name
        bundle = []
        for ident, (q, _, keys) in group.items():
            item = tasks[q]
            reports = {str(i): r for i, r in enumerate(visible(pack, keys), 1)}
            bundle.append(
                dict(id=ident, genre=item["genre"], question=item["question"], reports=reports)
            )
        immutable(folder / "panel.json", bundle)
        write(folder / "brief.txt", PROMPT + "\n\n" + NOTICE)
    immutable(DIRECTORY / "ids.json", groups)
    print("Blind clients", len(groups), flush=True)
    return groups


def load_answers(groups):
    tasks = cases()
    pack = load().pack
    source = {a: {} for a in BLIND}
    for name, group in groups.items():
        rows = read_table(
            DIRECTORY / name / "answers.tsv", ["id", "cite", "missing", "hypothesis", "test"], group
        )
        for row in rows:
            q, a, keys = group[row["id"]]
            try:
                picks, reply = parse(row, len(keys), False)
            except ValueError as exc:
                raise ValueError(f"{name} {row['id']} {exc}") from None
            chosen = [keys[i - 1] for i in picks]
            answer = dict(observations=visible(pack, chosen), **reply) if chosen else None
            source[a][q] = dict(keys=chosen, answer=answer)
    require(all(s.keys() == tasks.keys() for s in source.values()), "Incomplete answers")
    immutable(BASE / "answers.json", source)
    return source


async def verify(source):
    tasks = cases()
    records = read(BASE / "source.json")
    log = {a: {} for a in BLIND}
    with TemporaryDirectory(prefix="research-citations-") as home:
        async with connect(Path(home)) as client:
            for a, entries in source.items():
                for q, reply in entries.items():
                    keys = reply["keys"]
                    require(set(keys) <= set(records[q][a]["keys"]), "Outside set")
                    original = await checked(client, keys, tasks[q]["genre"])
                    require(
                        fields(original) == (reply["answer"]["observations"] if keys else []),
                        "Statement changed",
                    )
                    log[a][q] = keys
    immutable(BASE / "verified.json", log)
    print("Checked citations", sum(len(k) for x in log.values() for k in x.values()), flush=True)


def grade(*, read_only=False):
    source = load_answers(issue())
    if not read_only:
        asyncio.run(verify(source))
    tasks = cases(review=True)
    outputs = {a: {q: r["answer"] for q, r in source[a].items()} for a in BLIND}
    judging.issue(GRADES, tasks, outputs, splits=SPLITS)
    if read_only:
        grades = judging.align(GRADES, tasks, outputs, splits=SPLITS)
        readers = {
            a: {q: {n: m[n] for n in ("left", "right")} for q, m in rows.items()}
            for a, rows in grades.items()
        }
        immutable(BASE / "grades.json", readers)


def result(include_answers=True):
    lock()
    evidence = read(ROOT / "published/evidence.json")
    supplement = read(ROOT / "supplement/diagnostic.json")
    scan = read(ROOT / "supplement/results.json")["scan"]
    pool = supplement["study"]
    data = dict(
        cases=cases(review=True),
        plans=read_plans(),
        questions=read(BASE / "questions.json"),
        lock=read(BASE / "lock.json"),
        source=read(BASE / "source.json"),
        timing=read(BASE / "stdio-ms.json"),
        validated=read(BASE / "validated.json"),
        single=read(BASE / "single.json"),
        natural=read(BASE / "natural.json"),
    )
    scores = mapping_scores.earlier(audit, evidence, pool, scan, data["single"], data["natural"])
    scores["search"] = mapping_scores.audit_sources(audit, evidence, pool, data)
    print("Search", scores["search"]["tables"]["overall"]["counts"], scores["search"]["decision"])
    immutable(BASE / "display-scores.json", scores["search"])
    if include_answers:
        for field in ("answers", "verified", "grades"):
            data[field] = read(BASE / (field + ".json"))
        scores["answer"] = mapping_scores.audit_answers(audit, pool, data)
        print(
            "Answers", scores["answer"]["tables"]["overall"]["counts"], scores["answer"]["decision"]
        )
        immutable(BASE / "export/evidence.json", data)
        immutable(BASE / "export/scores.json", scores)


def read_plans():
    from .mapping_draw import plans

    return plans()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("stage", choices=["send", "display", "assess", "report"])
    cfg = p.parse_args()
    if cfg.stage == "send":
        issue()
    elif cfg.stage == "display":
        result(False)
    elif cfg.stage == "assess":
        grade()
    elif cfg.stage == "report":
        grade(read_only=True)
        result()
