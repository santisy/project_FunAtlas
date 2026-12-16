"""Create a source-only reading packet without any model judgments or study strata."""

from collections import Counter
from pathlib import Path

from research.label_recovery.panel import same_or_new

from .cards import Card
from .decision_pass import PRIVATE, load
from .queue import file_hash
from .receipts import canonical, digest, private_root
from .restore import FOLDER, ROOT
from .run import read_lines, save


def sample(name, sections, parents):
    base = ROOT / "audit" / name
    private_root(base)

    def order(part, key):
        return digest(f"FunAtlas/audit/{name}/{part}/{key}".encode())

    packet = []
    mapping = []
    for label, (rows, take) in sorted(sections.items()):
        if not 0 < take <= len(rows):
            raise ValueError("Insufficient claims")
        for r in sorted(rows, key=lambda r: order("draw", r["key"]))[:take]:
            key = r["key"]
            ident = order("blind", key)[:16]
            card = Card.model_validate(r["card"])
            packet.append({"id": ident, "passage": r["passage"], **card.model_dump()})
            mapping.append({"id": ident, "key": key, "group": label})
    packet.sort(key=lambda row: order("shuffle", row["id"]))
    if len({r["passage"] for r in packet}) != len(packet) or len({r["id"] for r in packet}) != len(
        packet
    ):
        raise ValueError("Duplicate audit item")
    save(base / "packet.jsonl", packet)
    save(base / "mapping.jsonl", mapping)
    seal = {
        "counts": dict(Counter(r["group"] for r in mapping)),
        "code": file_hash(Path(__file__)),
        "packet": file_hash(base / "packet.jsonl"),
        "mapping": file_hash(base / "mapping.jsonl"),
        "parents": {p.name: file_hash(p) for p in parents},
    }
    path = FOLDER / "audits"
    path.mkdir(exist_ok=True)
    same_or_new(path / (name + ".json"), canonical(seal) + b"\n")
    print(name, seal)


def audit_development():
    rows = {r["key"]: r["passage"] for r in load("study")}
    path = PRIVATE / "paired-study.jsonl"
    sections = {"passed": ([], 144), "held": ([], 36)}
    for result in read_lines(path):
        if "checked" not in result:
            continue
        key = result["key"]
        group = "passed" if result["verdict"] == "supported" else "held"
        sections[group][0].append({"key": key, "card": result["checked"], "passage": rows[key]})
    sample("development", sections, [path])


if __name__ == "__main__":
    audit_development()
