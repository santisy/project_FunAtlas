"""Audit all private development candidates without showing ranks, triage or author identities."""

import argparse
from hashlib import sha256
from pathlib import Path

from funatlas.studio.engine import encode
from research.maker_questions.run import questions

from .editions import parent, write_or_verify
from .meter import exclusive, read
from .propose import file_hash, locate
from .terms_dev import ROOT

PROBE = Path(".cache/v05/probe")


def panel(record):
    state = parent()
    folders = [[], []]
    mapping = {}
    for i, row in enumerate(questions()):
        q = row["id"]
        items = []
        for j, hit in enumerate(read(ROOT / q / "leads.json")["pool"]):
            item = locate(state.pack, hit, row["genre"], j)
            label = sha256(f"raw-probe/{q}/{item.key}".encode()).hexdigest()[:12]
            items.append({"id": label, "passage": item.text})
            mapping[label] = {"id": q, "key": item.key, "rank": j + 1}
        folders[i % 2].append(
            {
                "id": q,
                "question": row["question"],
                "criterion": row["criterion"],
                "items": sorted(items, key=lambda r: r["id"]),
            }
        )
    if len(mapping) != sum(len(q["items"]) for group in folders for q in group):
        raise ValueError("Repeated labels")
    for i, group in enumerate(folders):
        path = PROBE / f"packet-{i}.jsonl"
        write_or_verify(path, "".join(encode(r) + "\n" for r in group).encode(), record)
        print(i, file_hash(path), len(group), sum(len(q["items"]) for q in group))
    if record and not (PROBE / "map.json").exists():
        exclusive(PROBE / "map.json", mapping)
    if read(PROBE / "map.json") != mapping:
        raise ValueError("Review drift")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    panel(cli.parse_args().record)
