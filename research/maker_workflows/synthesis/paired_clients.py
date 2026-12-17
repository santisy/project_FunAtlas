"""A fixed report budget per task with two independent readings. No archive text leaves the trial."""

import argparse
import asyncio
from random import Random

from .cohort import fingerprint, immutable, read, require
from .contrast_review import PROMPT32
from .judging import align, issue, pairs, summarize
from .paired_plan import BASE, requests, seal
from .paired_search import check_cites, private_panels
from .transfer_clients import read_table, write

ARMS = {"public": "PQ", "private": "RH"}


def schedule(trial, kind):
    # Six tasks per private context and nine per public one. Balance treatments within every packet.
    order = list(trial)
    rng = Random(fingerprint(["paired", kind, order]))
    rng.shuffle(order)
    arms = ARMS[kind]
    groups = 4 if kind == "public" else 6
    result = {}
    for i in range(groups):
        for j in range(2):
            entries = [(q, arms[(pos + j) % 2]) for pos, q in enumerate(order[i::groups])]
            rng.shuffle(entries)
            result[f"group{len(result) + 1:02}"] = entries
    require(
        sorted([p for group in result.values() for p in group])
        == sorted((q, a) for a in arms for q in trial),
        "Repeated assignment",
    )
    return result


def send(kind, source):
    trial = requests()
    directory = BASE / kind / "maker"
    deck = {}
    for name, group in schedule(trial, kind).items():
        data = []
        ids = {}
        for i, (q, code) in enumerate(group, 1):
            slots = list(range(1, len(source[q][code]["records"]) + 1))
            Random(fingerprint([q, code, "shuffle"])).shuffle(slots)
            reports = {
                str(j): source[q][code]["records"][row - 1] for j, row in enumerate(slots, 1)
            }
            slot = f"r{i:02}"
            data.append(
                dict(
                    id=slot, genre=trial[q]["genre"], question=trial[q]["question"], reports=reports
                )
            )
            ids[slot] = [q, code, slots]
        immutable(directory / name / "panel.json", data)
        write(directory / name / "brief.txt", PROMPT32)
        deck[name] = ids
    immutable(directory / "ids.json", deck)
    return deck


def parse(row, n, single):
    picks = [] if row["cite"] == "-" else row["cite"].split(",")
    require(
        len(set(picks)) == len(picks) <= (1 if single else 2)
        and set(picks) <= {str(k) for k in range(1, n + 1)},
        "Cited slots",
    )
    draft = {k: None if row[k] == "-" else row[k] for k in ("missing", "hypothesis", "test")}
    require(
        (picks or not any(draft.values()))
        and sum(len(x.split()) for x in draft.values() if x) <= 95,
        "Length or missing references",
    )
    require(not single or not (draft["test"] or draft["hypothesis"]), "Unrequested proposal")
    return [int(p) for p in picks], draft


def collect(kind, source):
    trial = requests()
    arms = ARMS[kind]
    answers = {a: {} for a in arms}
    selected = {a: {} for a in arms}
    for name, group in send(kind, source).items():
        output = BASE / kind / "maker" / name / "answers.tsv"
        rows = read_table(output, ["id", "cite", "missing", "hypothesis", "test"], group)
        for row in rows:
            q, a, slots = group[row["id"]]
            try:
                picks, draft = parse(row, len(slots), trial[q]["kind"] == "personal")
            except ValueError as exc:
                raise ValueError(f"{name} {row['id']} {exc}") from None
            chosen = [slots[j - 1] for j in picks]
            selected[a][q] = chosen
            reports = [source[q][a]["records"][i - 1] for i in chosen]
            answers[a][q] = dict(observations=reports, **draft) if reports else None
    immutable(BASE / kind / "visible.json", answers)
    immutable(BASE / kind / "selected.json", selected)
    return answers, selected


def outcome(trial, arms, scores, source):
    metrics = summarize(scores, trial)
    a, b = arms
    stats = dict(
        counts=metrics,
        paired={f: pairs(scores[a], scores[b], trial, f) for f in ("complete", "useful", "flag")},
    )
    for name, fn in (("author", lambda q: q[0]), ("kind", lambda q: trial[q]["kind"])):
        stats[name] = {
            v: summarize(scores, [q for q in trial if fn(q) == v])
            for v in sorted({fn(q) for q in trial})
        }
    stats["volume"] = {
        code: {
            "entries": sum(len(g[code]["records"]) for g in source.values()),
            "characters": sum(
                len(r["statement"]) for g in source.values() for r in g[code]["records"]
            ),
        }
        for code in arms
    }
    return stats


def trace(source, selected):
    data = read(BASE / "search.json")
    log = {}
    for q, row in data.items():
        ids = [source[q]["H"]["keys"][i - 1] for i in selected["H"][q]]
        log[q] = dict(
            sources=len(ids),
            new=sum(k not in row["original"] for k in ids),
            chinese=sum(row["chosen"][k]["language"] == "schinese" for k in ids),
            longer=sum(len(row["parts"][k]) > 1 for k in ids),
            displaced=len(set(row["en"]) - set(row["revised"])),
            displaced_selected=sum(k not in row["en"] for k in ids),
        )
    immutable(BASE / "language.json", log)


def run(kind, action):
    seal()
    source = private_panels() if kind == "private" else read(BASE / "source-public.json")
    if action == "send":
        print(kind, "contexts", len(send(kind, source)))
        return
    answers, selected = collect(kind, source)
    trial = requests(review=True)
    folder = BASE / kind / "review"
    if action == "read":
        if kind == "public":
            asyncio.run(check_cites(selected))
        else:
            trace(source, selected)
        issue(folder, trial, answers, 2)
    if action == "score":
        require(
            (BASE / ("language.json" if kind == "private" else "verified.json")).is_file(),
            "Verify first",
        )
        scores = align(folder, trial, answers, 2)
        stats = outcome(trial, ARMS[kind], scores, source)
        immutable(folder / "summary.json", stats)
        print(kind, stats["counts"], stats["paired"])


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("kind", choices=ARMS)
    p.add_argument("action", choices=["send", "read", "score"])
    options = p.parse_args()
    run(options.kind, options.action)
