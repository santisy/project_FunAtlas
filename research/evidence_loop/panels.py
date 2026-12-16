"""Construct blinded packets from complete frozen arm outputs, before viewing any ratings."""

import json
import secrets
from hashlib import sha256
from pathlib import Path

from scripts.studio.first_turn import protocol as prior

from .editions import HERE, write_or_verify
from .meter import exclusive, read

FIELDS = ("mechanism", "answer", "experiment", "contrast")
DESIGN = ("offered", "empty", "controlled")
FACTS = ("standard", "fixed", "expanded")


def visible(row):
    if row is not None and row.get("status", "proposal") == "proposal":
        return {k: row[k] for k in FIELDS}
    return None


def mask(dest: Path, cases, arms, kind, record=False):
    path = dest / (kind + "-assignment.json")
    if record and not path.exists():
        dest.mkdir(mode=0o700, parents=True, exist_ok=True)
        salt = secrets.token_hex(32)
    else:
        salt = read(path)["salt"]
    labels = {}
    items = []
    for q, c in cases.items():
        names = sorted(arms, key=lambda a: sha256(f"{kind}/{salt}/{q}/{a}".encode()).digest())
        if set(c["answers"]) != set(arms):
            raise ValueError("Incomplete case")
        order = dict(zip("ABC", names, strict=True))
        labels[q] = order
        items.append({**c, "id": q, "answers": {k: c["answers"][v] for k, v in order.items()}})
    text = "".join(
        json.dumps(item, ensure_ascii=False, separators=(",", ":")) + "\n" for item in items
    )
    key = sha256(text.encode()).hexdigest()
    manifest = {"salt": salt, "sha256": key, "cases": labels}
    if record and not path.exists():
        exclusive(path, manifest)
    if read(path) != manifest:
        raise ValueError("Changed masking")
    write_or_verify(dest / (kind + "-panel.jsonl"), text.encode(), record)
    print(kind, len(items), key)
    return manifest


def development(record):
    original = read(prior.ROOT / "panels.json")["cases"]
    cases = {}
    for job in sorted(read(prior.ROOT / "assignment.json")["jobs"], key=lambda r: r["index"]):
        original_row = original[job["label"]]
        values = {
            a: visible(original_row["answers"][k])
            for k, x in job["answers"].items()
            for a in DESIGN[:2]
            if x == "original_" + a
        }
        i = job["index"]
        values["controlled"] = visible(read(Path(".cache/v05/dev/agency") / str(i) / "result.json"))
        cases[f"d{i + 1:02}"] = {**original_row, "answers": values}
    return mask(HERE / "development", cases, DESIGN, "design", record)


def factual(rows, folder, dest, record=False):
    cases = {}
    for row in rows:
        key = row["id"]
        answers = {}
        for arm in FACTS:
            data = read(folder / key / (arm + "-judged.json"))
            answers[arm] = {
                "answer": data["answer"],
                "citations": [
                    {field: item[field] for field in ("game", "statement", "limit")}
                    for item in data["sources"]
                ],
            }
        cases[key] = {
            "question": row["question"],
            "genre": row["genre"],
            "criterion": row["criterion"],
            "answers": answers,
        }
    return mask(dest, cases, FACTS, "facts", record)


if __name__ == "__main__":
    development(True)
