"""Load the question-only split. Independent readers may also see criteria."""

import csv
import json
from hashlib import sha256
from itertools import product
from pathlib import Path

from funatlas.studio.genres import LABELS

HERE = Path("research/maker_workflows/synthesis")
ROOT = Path(".cache/work/synthesis")
PAST = Path(".cache/work/engine")
AUTHORS = {
    "oak": "3615e7a95902237be9585d56dc69dc97cfd84173f6c5a9a6451532ab89778315",
    "ash": "b8138281f0825d557c51c8ee5e402c3f5517947effbf6bf9d6e0473f046a5f8d",
    "elm": "067f5902bc69fa71c27aaec48006409750142bc04d1d406b33398e7879874f33",
}
KINDS = ("action", "reaction", "synthesis", "contrast")


def require(test, reason):
    if not test:
        raise ValueError(reason)


def canonical(value):
    return json.dumps(
        value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).encode()


def fingerprint(obj):
    return sha256(canonical(obj)).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def immutable(path, value):
    if path.exists():
        require(canonical(read(path)) == canonical(value), f"Changed artifact {path.name}")
        return
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with path.open("xb") as f:
        f.write(canonical(value) + b"\n")


def fresh(*, review=False):
    result = {}
    for name, mark in AUTHORS.items():
        path = ROOT / name / "cases.tsv"
        require(sha256(path.read_bytes()).hexdigest() == mark, "Changed blind set")
        with path.open(encoding="utf8", newline="") as stream:
            reader = csv.DictReader(stream, delimiter="\t", quoting=csv.QUOTE_NONE)
            require(reader.fieldnames == ["genre", "kind", "question", "criterion"], "Wrong fields")
            rows = list(reader)
        require(
            [(r["genre"], r["kind"]) for r in rows] == list(product(LABELS, KINDS)),
            "Wrong task mix",
        )
        for i, r in enumerate(rows, 1):
            require(None not in r and all(s and s.isprintable() for s in r.values()), "Empty field")
            require(5 <= len(r["question"].split()) <= 55, "Invalid question")
            if not review:
                del r["criterion"]
            result[f"{name[0]}{i:02}"] = r
    require(
        len(set(r["question"].casefold() for r in result.values())) == len(result) == 72,
        "Repeated question",
    )
    return result


def development():
    from research.maker_workflows.engine import agent_cases

    agent_cases.verify()
    return {
        q: dict(genre=r["genre"], question=r["question"], kind="account")
        for q, r in agent_cases.cases().items()
        if r["stratum"] == "free"
    }


if __name__ == "__main__":
    raw = fresh(review=True)
    print(len(raw), fingerprint(raw), fingerprint(fresh()))
    print(len(development()), fingerprint(development()))
