"""Rebuild the masked panels and verify the independent maker study without a model or DB."""

import argparse
from collections import Counter
from pathlib import Path

from funatlas.studio.design_evidence import channel_of
from funatlas.studio.discovery import cite, describe
from scripts.studio.field.audit import lines, require, tsv
from scripts.studio.field.depth_answers import ARMS, LIMIT, charge, check_session
from scripts.studio.field.depth_answers_score import public_answer, validate_turn
from scripts.studio.field.depth_search import editions
from scripts.studio.field.replay import read
from scripts.studio.host import digest
from scripts.studio.reference_check import write
from scripts.studio.v4_dialogue_live import usage

from .run import GROUPS, HERE, MODES, pairs, questions, registration, searches

SIDES = ("left", "right")
ROUTES = (*MODES, "window", "citations")
LABELS = ("none", "partial", "direct")
ANSWER = ("panel", "side", "support", "grounded", "boundary", "reason")
SOURCE = ("panel", "slot", "support", "reason")


def replay(root, packs, items):
    transcript = list(lines(root / "turns.jsonl"))
    header, *rows = transcript
    seed = header["seed"]
    seal = registration(packs, seed)
    require(
        seal == read(root / "seal.json")
        and set(header) == {"seed", "registration", "sessions"}
        and header["registration"] == digest(seal),
        "Registration mismatch",
    )
    sessions = header["sessions"]
    require(set(sessions) == set(ARMS) and sessions["base"] == sessions["update"], "Session drift")
    check_session(sessions["base"])
    pack = packs[1]
    edition = seal["editions"][1]
    paths = {q["id"]: {} for q in items}
    queries = list(searches(items))
    for spec, row in zip(queries, rows[: len(queries)], strict=True):
        keys = row["keys"]
        f = spec["filters"]
        require(len(keys) == len(set(keys)) <= f["limit"], "Bad result count")
        for key in keys:
            require(
                key in pack.apps
                and pack.genres[pack.apps[key]] == f["genre"]
                and channel_of(pack, key) in ("review", "discussion"),
                "Search crossed scope",
            )
        proof = describe(pack, edition, keys).model_dump(mode="json") if keys else None
        require(
            row == dict(**spec, keys=keys, edition=edition, proof=digest(proof)), "Search drift"
        )
        paths[spec["id"]][f["match"]] = keys
    answers = {}
    spent = 0
    stopped = False
    turns = rows[len(queries) :]
    for spec, row in zip(pairs(items), turns, strict=True):
        arm, label = spec["arm"], spec["id"]
        require((spent >= LIMIT or stopped) == (row.get("failure") == "stopped"), "Invalid stop")
        validate_turn(packs[ARMS.index(arm)], spec, row)
        answers[label, arm] = row
        if arm == "update":
            body = row.get("response", {})
            paths[label]["window"] = body.get("retrieved", [])
            paths[label]["citations"] = [r["key"] for r in body.get("sources", [])]
            require(set(paths[label]["citations"]) <= set(paths[label]["window"]), "Extra citation")
        spent += charge(row)
        stopped = row.get("failure") not in (None, "invalid")
    provenance = dict(
        registration=digest(seal),
        transcript=digest(transcript),
        receipts={
            arm: usage(
                [
                    r
                    for t in turns
                    if t["arm"] == arm
                    for r in t.get("response", {}).get("receipts", [])
                ]
            )
            for arm in ARMS
        },
    )
    return seed, paths, answers, provenance


def mask(items, seed, paths, answers, pack):
    panels = {"answers": [], "sources": []}
    mapping = {"answers": {}, "sources": {}}
    for kind in panels:
        order = sorted(items, key=lambda q, kind=kind: digest([seed, kind, q["id"]]))
        for i, item in enumerate(order, 1):
            label = item["id"]
            panel = dict(panel=i, question=item["question"], criterion=item["criterion"])
            pool = set().union(*paths[label].values())
            choices = ARMS if kind == "answers" else pool
            ordered = sorted(
                choices, key=lambda k, kind=kind, label=label: digest([seed, kind, label, k])
            )
            if kind == "answers":
                for side, arm in zip(SIDES, ordered, strict=True):
                    mapping[kind][str(i), side] = (label, arm)
                    panel[side] = public_answer(answers[label, arm])
            else:
                panel["records"] = []
                for slot, key in enumerate(ordered, 1):
                    mapping[kind][str(i), str(slot)] = (label, key)
                    c = cite(pack, key)
                    panel["records"].append(
                        dict(
                            slot=slot,
                            game=c.game,
                            statement=c.statement,
                            version=c.version,
                            limit=c.limit,
                        )
                    )
            panels[kind].append(panel)
    return panels, mapping


def ratings(raw, mapping, fields):
    marks = {}
    for expected, row in zip(mapping, raw, strict=True):
        require(
            tuple(row) == fields
            and (row[fields[0]], row[fields[1]]) == expected
            and row["support"] in LABELS
            and row["reason"].isprintable()
            and 10 <= len(row["reason"]) <= 300,
            "Invalid or out-of-order judgment",
        )
        if fields == ANSWER:
            require(all(row[k] in ("0", "1") for k in ("grounded", "boundary")), "Invalid flag")
        marks[mapping[expected]] = row
    return marks


def grade(row, mark):
    body = row.get("response")
    support = mark["support"]
    grounded = mark["grounded"] == "1"
    boundary = mark["boundary"] == "1"
    require(
        body or (support == "none" and not grounded and not boundary), "Missing answer credited"
    )
    inspected = bool(body and body["references"] and "inspection" in row and "failure" not in row)
    return dict(
        support=support,
        grounded=grounded,
        boundary=boundary,
        failure=row.get("failure"),
        delivered=bool(body),
        inspected=inspected,
        passed=inspected and grounded and support == "direct",
        useful=inspected and grounded and support != "none",
    )


def aggregate(cases):
    def side(arm):
        turns = [r[arm] for r in cases]
        other = [r for r in turns if r["delivered"] and r["support"] != "direct"]
        return dict(
            **{k: sum(r[k] for r in turns) for k in ("delivered", "inspected", "passed", "useful")},
            ungrounded=sum(r["delivered"] and not r["grounded"] for r in turns),
            nondirect=len(other),
            boundaries=sum(r["boundary"] for r in other),
            support=dict(Counter(r["support"] for r in turns)),
            failures=dict(Counter(r["failure"] for r in turns if r["failure"])),
        )

    def related(route):
        best = [r["routes"][route] for r in cases]
        return dict(direct=best.count("direct"), related=len(best) - best.count("none"))

    return dict(
        n=len(cases),
        base=side("base"),
        update=side("update"),
        gains=[r["id"] for r in cases if r["update"]["passed"] and not r["base"]["passed"]],
        losses=[r["id"] for r in cases if r["base"]["passed"] and not r["update"]["passed"]],
        routes={route: related(route) for route in ROUTES},
        uncited=[
            r["id"]
            for r in cases
            if r["routes"]["window"] == "direct" and r["routes"]["citations"] != "direct"
        ],
        missed=[
            r["id"]
            for r in cases
            if r["routes"]["window"] == "direct" and not r["update"]["passed"]
        ],
    )


def evaluate(root, panels, mapping, answers, paths, provenance):
    records = {k: list(tsv(root / f"{k}.tsv")) for k in panels}
    marks = ratings(records["answers"], mapping["answers"], ANSWER)
    sources = ratings(records["sources"], mapping["sources"], SOURCE)
    cases = []
    for i, q in enumerate(questions()):
        label = q["id"]
        routes = {
            route: max(
                (sources[label, k]["support"] for k in paths[label][route]),
                key=LABELS.index,
                default="none",
            )
            for route in ROUTES
        }
        cases.append(
            dict(
                id=label,
                genre=q["genre"],
                scope="situational" if i % 2 else "mechanic",
                **{arm: grade(answers[label, arm], marks[label, arm]) for arm in ARMS},
                routes=routes,
            )
        )
    return dict(
        **provenance,
        panels={k: digest(v) for k, v in panels.items()},
        readings={k: digest(v) for k, v in records.items()},
        unique_sources=len(sources),
        all=aggregate(cases),
        by_group={g: aggregate([c for c in cases if c["genre"] == g]) for g in GROUPS},
        by_scope={
            s: aggregate([c for c in cases if c["scope"] == s]) for s in ("mechanic", "situational")
        },
        cases=cases,
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=HERE, help="Record directory")
    action = cli.add_mutually_exclusive_group()
    action.add_argument("--mask", type=Path, help="Write masked panels in a new directory")
    action.add_argument("--write", action="store_true", help="Score a fresh run once")
    args = cli.parse_args()
    packs, items = editions(), questions()
    seed, paths, answers, provenance = replay(args.root, packs, items)
    panels, mapping = mask(items, seed, paths, answers, packs[1])
    if args.mask:
        args.mask.mkdir(mode=0o700, parents=True, exist_ok=False)
        for k, v in panels.items():
            write(args.mask / f"{k}.json", v)
            print(k, len(mapping[k]), digest(v))
        return
    result = evaluate(args.root, panels, mapping, answers, paths, provenance)
    target = args.root / "summary.json"
    if args.write:
        write(target, result)
    else:
        require(result == read(target), "Changed comparison")
    print(result["all"])


if __name__ == "__main__":
    main()
