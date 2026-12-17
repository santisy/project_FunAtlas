"""Validate synthetic author files without disclosing prompts before the comparison."""

import csv
import hashlib
import io
import itertools
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path(".cache/work/engine/blind")
ORDER = ("deckbuilder", "puzzle", "management", "idle", "arcade", "tabletop")
KINDS = ("action", "response", "friction", "reason")
AUTHORS = {
    "A": "445a7be5051e4314c4e77aa2eeea44d8be8c8b03fed3ba0166b8ef47c07bb3ea",
    "B": "4775aa736db5d1c1fff8f5aff41f4abb4c0325a225fcbaef0005b844a29e0bd8",
}
PROTOCOL = "219805d029f7275c9ec3c566523d0c73b814d0959dde87b00431e72ac34f8371"


def digest(data: bytes):
    return hashlib.sha256(data).hexdigest()


def read_verified(root=ROOT):
    if digest((HERE / "local-protocol.md").read_bytes()) != PROTOCOL:
        raise ValueError("Protocol mismatch")
    cases = {}
    for part, token in AUTHORS.items():
        data = (root / part / "prompts.tsv").read_bytes()
        if digest(data) != token:
            raise ValueError("Prompt hash mismatch")
        table = csv.DictReader(io.StringIO(data.decode("utf8")), delimiter="\t", strict=True)
        if table.fieldnames != ["genre", "kind", "question", "criterion"]:
            raise ValueError("Unexpected file format")
        rows = list(table)
        if [(r["genre"], r["kind"]) for r in rows] != list(itertools.product(ORDER, KINDS)):
            raise ValueError("Check case numbers and kinds")
        for i, r in enumerate(rows, 1):
            if None in r or not all(v and v.strip() == v and v.isprintable() for v in r.values()):
                raise ValueError("Empty field or invalid character")
            if not (
                15 <= len(r["question"].split()) <= 44
                and 10 <= len(r["criterion"].split()) <= 42
                and len(r["question"]) <= 600
            ):
                raise ValueError("Review request length")
            cases[f"{part}{i:02d}"] = r
    if len({r["question"].casefold() for r in cases.values()}) != len(cases):
        raise ValueError("Duplicate prompt")
    return cases


if __name__ == "__main__":
    print("Verified", len(read_verified()), "distinct, masked tasks")
