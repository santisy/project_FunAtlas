"""Reconstruct blinded assignments and recompute all votes without a network or database."""

import csv
import json
from collections import Counter
from hashlib import sha256
from math import comb
from pathlib import Path
from random import Random

ROOT = Path(".cache/work/engine")
COLUMNS = {
    "source": ("direct", "useful", "unsafe"),
    "design": ("legal", "one", "choice", "measure"),
    "followup": ("legal", "one", "choice", "measure", "updated"),
}
NAMES = {
    "dev-source": ("writer", "staged"),
    "dev-design": ("standard", "literal"),
    "original-qa": ("published", "candidate"),
    "confirm-source": ("published", "candidate"),
    "confirm-design": ("published", "candidate"),
    "confirm-followup": ("published", "candidate"),
    "replicate-source": ("published", "candidate"),
    "replicate-design": ("published", "candidate"),
    "replicate-followup": ("published", "candidate"),
    "support-dev-source": ("published", "single"),
    "answer-dev-source": ("published", "single"),
    "bridge-source": ("published", "candidate"),
    "correction-followup": ("published", "revision"),
    "agent-source": ("anchored", "hybrid"),
    "semantic-source": ("anchored", "semantic"),
    "decision-initial": ("base", "review"),
    "decision-revision": ("base", "review"),
    "decision-earlier": ("base", "review"),
}


def read(path):
    return json.loads(path.read_bytes())


def fp(obj):
    data = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return sha256(data.encode()).hexdigest()


def require(condition, label):
    if not condition:
        raise ValueError(label)


def pair(a, b):
    wins = sum(y and not x for x, y in zip(a, b, strict=True))
    losses = sum(x and not y for x, y in zip(a, b, strict=True))
    n = wins + losses
    p = min(1, sum(comb(n, i) for i in range(min(wins, losses) + 1)) * 2 / 2**n)
    return dict(
        n=len(a),
        before=sum(a),
        after=sum(b),
        gains=wins,
        losses=losses,
        ties=len(a) - n,
        sign_p=round(p, 6),
    )


def order(seed, side, values, mapping):
    rng = Random(seed + side)
    codes = []
    for q in sorted(values):
        known = {}
        for arm in sorted(values[q]):
            h = fp(values[q][arm])
            if h not in known:
                known[h] = f"{rng.getrandbits(40):010x}"
            assignment = mapping[known[h]]
            require(
                assignment["question"] == q and arm in assignment["arms"], "Unmatched allocation"
            )
        group = list(known.values())
        rng.shuffle(group)
        codes.append(group)
    rng.shuffle(codes)
    return codes


def read_panel(path):
    seal = read(path / "seal.json")
    names = COLUMNS[seal["group"]]
    members = []
    comments = []
    for side in ("alpha", "beta"):
        ids = seal["readers"][side]["mapping"]
        raw = read(path / side / "panel.json")
        require(fp(raw) == seal["readers"][side]["panel"], "Panel hash")
        prompts = {}
        values = {}
        layout = []
        for block in raw:
            options = block["options"]
            layout.append([row["id"] for row in options])
            q = ids[options[0]["id"]]["question"]
            require(q not in prompts, "Repeated case")
            prompts[q] = {k: v for k, v in block.items() if k != "options"}
            values[q] = {}
            for option in options:
                item = ids[option["id"]]
                require(
                    item["question"] == q and fp(option["response"]) == item["sha256"],
                    "Answer hash",
                )
                for arm in item["arms"]:
                    require(arm not in values[q], "Repeated arm")
                    values[q][arm] = option["response"]
        require(
            fp(prompts) == seal["prompts"] and fp(values) == seal["responses"], "Manifest drift"
        )
        require(order(seal["seed"], side, values, ids) == layout, "Randomization")
        require(
            Counter(k for keys in layout for k in keys) == Counter(ids.keys()), "Invalid roster"
        )
        votes = {q: {} for q in prompts}
        reasons = {q: {} for q in prompts}
        with (path / side / "grades.tsv").open(encoding="utf8", newline="") as f:
            reader = csv.DictReader(f, delimiter="\t")
            require(reader.fieldnames == ["id", *names, "reason"], "Grading columns")
            rows = list(reader)
        require(
            Counter(r["id"] for r in rows) == Counter(ids.keys()), "Missing or duplicate judgment"
        )
        for row in rows:
            require(
                None not in row
                and row["reason"].strip()
                and all(row[k] in {"0", "1"} for k in names),
                "Invalid judgment",
            )
            bit = {k: row[k] == "1" for k in names}
            if seal["group"] == "source":
                require(
                    (not bit["direct"] or bit["useful"]) and not (bit["unsafe"] and bit["useful"]),
                    "Contradictory reading",
                )
            mapping = ids[row["id"]]
            for a in mapping["arms"]:
                q = mapping["question"]
                votes[q][a] = bit
                reasons[q][a] = row["reason"]
        members.append(votes)
        comments.append(reasons)
    grades = {q: {} for q in prompts}
    agreement = Counter()
    for q in prompts:
        seen = set()
        for a, answer in values[q].items():
            item = {}
            h = fp(answer)
            for k in names:
                x, y = (r[q][a][k] for r in members)
                item[k] = (x or y) if k == "unsafe" else (x and y)
                if h not in seen:
                    agreement[k] += int(x == y)
            seen.add(h)
            if seal["group"] != "source":
                item["complete"] = all(item.values())
            grades[q][a] = item
    summary = totals(grades)
    require(
        dict(summary=summary, individual=members, grades=grades) == read(path / "scores.json"),
        "Score mismatch",
    )
    return dict(
        group=seal["group"],
        n=len(grades),
        distinct=len(ids),
        agreement=dict(agreement),
        prompts=prompts,
        responses=values,
        individual=members,
        reasons=comments,
        grades=grades,
        summary=summary,
    )


def totals(grades):
    return {
        a: {k: sum(row[a][k] for row in grades.values()) for k in cols}
        for a, cols in next(iter(grades.values())).items()
    }


def contrast(grades, arms):
    return {
        k: pair(*([g[a][k] for g in grades.values()] for a in arms))
        for k in next(iter(grades.values()))[arms[0]]
    }


def summary(name, panel):
    arms = NAMES[name]
    grades = panel["grades"]
    result = {k: panel[k] for k in ("group", "n", "distinct", "agreement", "summary")}
    result.update(contrast=arms, paired=contrast(grades, arms))
    if name in {
        "replicate-source",
        "support-dev-source",
        "answer-dev-source",
        "agent-source",
        "semantic-source",
        "bridge-source",
    }:
        groups = {}
        for key, prefix in (("target", "t"), ("edit", "x"), ("free", "enswfop")):
            sel = {q: v for q, v in grades.items() if q[0] in prefix}
            groups[key] = dict(n=len(sel), summary=totals(sel), paired=contrast(sel, arms))
        require(sum(g["n"] for g in groups.values()) == len(grades), "Missing stratum")
        result["strata"] = groups
    return result


def evaluate(root=ROOT):
    return {name: summary(name, read_panel(root / name)) for name in NAMES}


if __name__ == "__main__":
    for name, report in evaluate().items():
        print(name, report["n"], report["distinct"], report["agreement"])
