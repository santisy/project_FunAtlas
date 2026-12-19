"""Compare both proposals with a used precedent and a retrieved but unused one."""

from __future__ import annotations

import argparse
import re
from collections import Counter

from . import decisions, metrics
from .author import TASKS
from .common import HERE, WORK, check, digest, fingerprint, read, save, sort_key
from .transfer.final_scores import REPLAY
from .transfer.full import ALL
from .transfer.outcomes import PROMPTS
from .transfer.plan_search import POOLS

LOCAL = WORK / "influence"
PLAN = HERE / "influence.md"
LABELS = HERE / "annotations/influence.tsv"
EXPORT = HERE / "evidence/influence.json"
WRITERS = ("selected", "unaided")
SOURCES = ("given", "alternative")
PUBLIC = HERE / "evidence"


def grams(text, n):
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {tuple(words[i : i + n]) for i in range(len(words) - n + 1)}


def echo(question, proposal, statement, n):
    additions = grams(statement, n) - grams(question, n)
    return any(grams(proposal[field], n) & additions for field in decisions.VISIBLE)


def competitor(docs, pool, k, excluded):
    original = docs[k]
    choices = [
        v
        for v in pool[:16]
        if v not in excluded
        and docs[v]["allowed"]
        and all(docs[v][f] != original[f] for f in ("document", "app", "text"))
    ]
    return min(choices, key=lambda a: docs[a]["role"] != original["role"], default=None)


def frame():
    check(
        fingerprint(PLAN) == "eb103de93d351480e3b5bc0770cee4186fdad8bd039b8b85773c76c23c60454c",
        "Changed reading plan",
    )
    tasks, docs, pools, answers = map(read, (TASKS, ALL, POOLS, PROMPTS))
    discovery = read(REPLAY)["discovery"]
    scored = read(PUBLIC / "decisions.json")
    excluded = read(PUBLIC / "integrity.json")["unmatched"]
    exposed = set(read(HERE / "lab/examples.json"))
    rows = {}
    for q in sorted(tasks, key=lambda q: sort_key("contribution-slot", q)):
        slot = scored[q]
        query = tasks[q]["question"]
        arm = discovery[q]["routes"]["review_literal"]
        k = arm["key"]
        status = "complete"
        alternate = None
        if not slot["intact"]:
            status = "missing"
        elif not k:
            status = "abstained"
        elif not all(answers[q][a] for a in WRITERS):
            status = "transport"
        else:
            keys = pools[q]["literal"]
            check(k in keys and k not in excluded and docs[k]["allowed"], "Inadmissible source")
            alternate = competitor(docs, keys, k, excluded)
            if not alternate:
                status = "no_alternative"
        row = dict(
            batch=slot["batch"],
            arm=k,
            alternative=alternate,
            status=status,
            eligible=bool(slot["unseen"] and not slot["independent"]),
            exposed=q in exposed,
            mixed_read=discovery[q]["sampled"],
        )
        rows[q] = row
        if alternate:
            sources = dict(given=k, alternative=alternate)
            row["same_role"] = docs[k]["role"] == docs[alternate]["role"]
            row["raw"] = dict(
                brief=query,
                statements={
                    s: dict(role=docs[key]["role"], text=docs[key]["text"])
                    for s, key in sources.items()
                },
                actions={a: decisions.visible(answers[q][a]) for a in WRITERS},
            )
    check(
        len(rows) == 216 and sum(r["eligible"] for r in rows.values()) == 65,
        "Unexpected membership",
    )
    return rows


def prepare():
    rows = frame()
    identifiers = []
    panel = []
    for q, r in rows.items():
        if not r["eligible"] or r["exposed"] or r["status"] != "complete":
            continue
        sources = sorted(SOURCES, key=lambda s: sort_key("contribution-reference", [q, s]))
        writers = sorted(WRITERS, key=lambda a: sort_key("contribution-action", [q, a]))
        raw = r["raw"]
        panel.append(
            dict(
                brief=raw["brief"],
                statements=[raw["statements"][s] for s in sources],
                actions=[raw["actions"][s] for s in writers],
            )
        )
        identifiers.append((q, sources, writers))
    save(LOCAL / "panel.json", panel)
    save(
        LOCAL / "before.json",
        dict(
            plan=fingerprint(PLAN),
            method=fingerprint(HERE / "influence.py"),
            panel=digest(panel),
            order=digest(identifiers),
            cohort=digest(rows),
        ),
    )
    return rows, panel, identifiers


def show(panel, start, end):
    for i, row in enumerate(panel[start - 1 : end], start):
        print(i, row["brief"])
        for j, s in enumerate(row["statements"], 1):
            print(j, s["role"], s["text"])
        for a, r in zip("AB", row["actions"], strict=True):
            print(a, *[r[k] for k in decisions.VISIBLE])


def opportunity(source, writer, grades):
    return grades[source][writer] == "U"


def unmask(rows, identifiers):
    votes = LABELS.read_text(encoding="utf8").strip().splitlines()
    check(len(votes) == len(identifiers), "Finish the entire masked panel first")
    for i, (line, (q, sources, writers)) in enumerate(zip(votes, identifiers, strict=True), 1):
        slot, kind, marks, why = line.split("\t")
        check(
            int(slot) == i
            and kind in ("S", "D", "P")
            and re.fullmatch("[UEX-]{4}", marks)
            and why.strip(),
            "Invalid annotation",
        )
        scores = {
            s: {a: marks[j * 2 + k] for k, a in enumerate(writers)} for j, s in enumerate(sources)
        }
        rows[q].update(mask=i, comparison=kind, reader=scores)
    return rows


def result():
    rows, _, keys = prepare()
    rows = unmask(rows, keys)
    for r in rows.values():
        if raw := r.pop("raw", None):
            r["echo"] = {
                str(n): {
                    s: {
                        a: echo(raw["brief"], draft, note["text"], n)
                        for a, draft in raw["actions"].items()
                    }
                    for s, note in raw["statements"].items()
                }
                for n in (2, 3, 4)
            }
    save(LOCAL / "after.json", dict(labels=fingerprint(LABELS), output=digest(rows)))
    save(EXPORT, rows)
    return rows


def contrast(rows, score):
    """Compare the two within-question margins. A two-point difference keeps its magnitude."""
    cells = Counter()
    diffs = []
    for row in rows:
        values = {}
        for s in SOURCES:
            for w in WRITERS:
                flag = score(row, s, w)
                values[s, w] = int(flag)
                cells[s + "_" + w] += int(flag)
        primary, alternate = [values[s, "selected"] - values[s, "unaided"] for s in SOURCES]
        diffs.append(dict(delta=primary - alternate, group=row["batch"]))
    values = Counter(x["delta"] for x in diffs)
    return dict(
        n=len(rows),
        cells=dict(cells),
        gains=values[1] + values[2],
        losses=values[-1] + values[-2],
        neutral=values[0],
        net=sum(r["delta"] for r in diffs) / len(rows),
        interval=metrics.cluster_interval(diffs, "group"),
        sign=metrics.sign_test(values[1] + values[2], values[-1] + values[-2]),
    )


def summarize(rows):
    labeled = [r for r in rows.values() if "reader" in r]
    complete = [r for r in rows.values() if r["status"] == "complete"]
    return dict(
        slots=dict(Counter(r["status"] for r in rows.values())),
        eligible=dict(Counter(r["status"] for r in rows.values() if r["eligible"])),
        changes=dict(Counter(r["comparison"] for r in labeled)),
        all_codes={
            s + "_" + w: dict(Counter(r["reader"][s][w] for r in labeled))
            for s in SOURCES
            for w in WRITERS
        },
        same_role=sum(r["same_role"] for r in complete),
        panel=contrast(labeled, lambda r, s, w: opportunity(s, w, r["reader"])),
        stricter=contrast(
            [r for r in labeled if not r["mixed_read"]],
            lambda r, s, w: opportunity(s, w, r["reader"]),
        ),
        echo={
            str(n): contrast(complete, lambda r, s, w, n=n: r["echo"][str(n)][s][w])
            for n in (2, 3, 4)
        },
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--show", type=int, nargs=2)
    cli.add_argument("--score", action="store_true")
    args = cli.parse_args()
    if args.score:
        scored = summarize(result())
        save(PUBLIC / "contribution.json", scored)
        for name, value in scored.items():
            print(name, value)
    else:
        _, shown, _keys = prepare()
        print("Masked pairs", len(shown), digest(shown))
        if args.show:
            show(shown, *args.show)
