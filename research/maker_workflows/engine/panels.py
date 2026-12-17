"""Independent answer grading. Strip methods, receipts and ranks before revealing drafts."""

import argparse
import csv
import json
from collections import defaultdict
from hashlib import sha256
from random import Random
from secrets import token_hex

from research.evidence_loop.meter import exclusive
from research.maker_workflows.development_cases import cases, criteria

from .bench import ROOT, read, write

SIDES = ("alpha", "beta")
COLUMNS = {
    "source": ("direct", "useful", "unsafe"),
    "design": ("legal", "one", "choice", "measure"),
    "followup": ("legal", "one", "choice", "measure", "updated"),
}
FIELDS = ("status", "answer", "revision", "mechanism", "contrast", "experiment", "question")


def fingerprint(obj):
    return sha256(
        json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()


def present(result, docs):
    if not result:
        return None
    obj = {k: result[k] for k in FIELDS if result.get(k)}
    obj["citations"] = [
        {"game": docs[r["key"]]["game"], "record": r["excerpt"], "limit": docs[r["key"]]["limit"]}
        for r in result.get("references", [])
    ]
    return obj


def public_inputs():
    with open("research/evidence_loop/prospective/maker.tsv", encoding="utf-8") as f:
        return {
            r["id"]: {k: r[k] for k in ("question", "criterion")}
            for r in csv.DictReader(f, delimiter="\t")
        }


def documents():
    from funatlas.studio.snapshot import load

    s = load().pack
    return {
        k: dict(game=s.listing(k).title, limit=n.limit, statement=n.statement)
        for k, n in s.notes.items()
    } | {
        p.id: dict(
            game=s.listing(p.id).title,
            limit=p.limit if hasattr(p, "limit") else "Store listing",
            statement=p.statement,
        )
        for p in s.proposals.values()
    }


def development(group):
    docs = documents()
    if group == "source":
        prompts = public_inputs()
        rows = [v for v in read(ROOT / "components.json") if v["arm"] == "writer"] + read(
            ROOT / "calibration.json"
        )
        values = defaultdict(dict)
        for row in rows:
            values[row["question"]][row["arm"]] = present(row["result"], docs)
    elif group == "design":
        values = {
            q: {a: present(d["result"], docs) for a, d in t["arms"].items()}
            for q, t in read(ROOT / "writer-comparison.json").items()
        }
        for q, row in read(ROOT / "literal.json").items():
            values[q]["literal"] = present(row["result"], docs)
        prompts = {
            c.id: dict(
                question=c.question,
                brief=c.brief,
                observation=c.observation,
                criterion=criteria()[c.id],
            )
            for c in cases()
            if c.group == "first_turn"
        }
    else:
        raise ValueError("Use the registered confirmation driver")
    return prompts, values


def masked(folder, prompts, values, group, *, seed=None):
    if prompts.keys() != values.keys():
        raise ValueError("Missing cases")
    folder.mkdir(parents=True, exist_ok=True)
    if (folder / "seal.json").exists():
        raise ValueError("Panel already sealed")
    keys = {}
    all_arms = set(next(iter(values.values())))
    for q in prompts:
        if set(values[q]) != all_arms:
            raise ValueError("Unequal conditions")
    seed = seed or token_hex(32)
    for side in SIDES:
        rng = Random(seed + side)
        block = folder / side
        block.mkdir(exist_ok=True)
        panel = []
        mapping = {}
        for q, p in sorted(prompts.items()):
            seen = {}
            options = []
            for a, obj in sorted(values[q].items()):
                digest = fingerprint(obj)
                if digest not in seen:
                    code = f"{rng.getrandbits(40):010x}"
                    if code in mapping:
                        raise ValueError("Collision")
                    seen[digest] = code
                    mapping[code] = dict(question=q, arms=[], sha256=digest)
                    options.append(dict(id=code, response=obj))
                mapping[seen[digest]]["arms"].append(a)
            rng.shuffle(options)
            panel.append(dict(**p, options=options))
        rng.shuffle(panel)
        keys[side] = dict(panel=fingerprint(panel), mapping=mapping)
        write(block / "panel.json", panel)
    exclusive(
        folder / "seal.json",
        dict(
            seed=seed,
            group=group,
            prompts=fingerprint(prompts),
            responses=fingerprint(values),
            readers=keys,
        ),
    )
    print("Sealed", group, len(prompts), len(all_arms), [len(v["mapping"]) for v in keys.values()])


def ballots(folder, group):
    seal = read(folder / "seal.json")
    if seal["group"] != group:
        raise ValueError("Different type of questions")
    names = COLUMNS[group]
    output = []
    for side in SIDES:
        block = folder / side
        evidence = seal["readers"][side]
        if evidence["panel"] != fingerprint(read(block / "panel.json")):
            raise ValueError("Panel changed during assessment")
        ids = evidence["mapping"]
        grades = defaultdict(dict)
        seen = set()
        with (block / "grades.tsv").open(encoding="utf-8") as f:
            reader = csv.DictReader(f, delimiter="\t")
            if reader.fieldnames != ["id", *names, "reason"]:
                raise ValueError("Unexpected columns")
            for row in reader:
                c = row["id"]
                if (
                    c in seen
                    or c not in ids
                    or None in row
                    or not row["reason"].strip()
                    or any(row[k] not in {"0", "1"} for k in names)
                ):
                    raise ValueError(f"Bad grade {c}")
                seen.add(c)
                obj = {k: row[k] == "1" for k in names}
                if group == "source" and (
                    (obj["direct"] and not obj["useful"]) or (obj["unsafe"] and obj["useful"])
                ):
                    raise ValueError(f"Conflicting decisions on {c}")
                for a in ids[c]["arms"]:
                    grades[ids[c]["question"]][a] = obj
        if seen != set(ids):
            raise ValueError(f"{side} missing {sorted(set(ids) - seen)}")
        output.append(grades)
    return output


def score(folder, group):
    ballots_by_side = ballots(folder, group)
    grades = {}
    names = COLUMNS[group]
    for q in sorted(ballots_by_side[0]):
        grades[q] = {}
        for a in sorted(ballots_by_side[0][q]):
            row = {
                k: (any if k == "unsafe" else all)(v[q][a][k] for v in ballots_by_side)
                for k in names
            }
            if group != "source":
                row["complete"] = all(row.values())
            grades[q][a] = row
    summary = {
        a: {k: sum(r[a][k] for r in grades.values()) for k in keys}
        for a, keys in next(iter(grades.values())).items()
    }
    write(folder / "scores.json", dict(summary=summary, individual=ballots_by_side, grades=grades))
    print(json.dumps(summary, indent=2))
    return grades


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("group", choices=("source", "design"))
    ap.add_argument("--score", action="store_true")
    args = ap.parse_args()
    folder = ROOT / ("dev-" + args.group)
    if args.score:
        score(folder, args.group)
    else:
        masked(folder, *development(args.group), args.group)
