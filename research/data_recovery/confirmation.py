"""Build an untouched, score-blind bilingual replication of the passage screen."""

import heapq
from collections import Counter, defaultdict

from research.label_recovery.panel import same_or_new
from scripts.studio.field.coverage_draw_rank import signal

from .decision_pass import PRIVATE, load
from .filter_draw import PUBLIC
from .queue import PARENT, file_hash
from .receipts import canonical, digest, private_root
from .restore import FOLDER, ROOT
from .routing import register
from .run import save

AUDIT = ROOT / "confirm"
QUOTA = {"english": 60, "schinese": 30}


def order(part, source):
    return digest(f"screen-confirm-02/{part}/{source}".encode())


def draw(rows, blocked, group):
    cells = defaultdict(list)
    for row in rows:
        source = row["source"]["sha256"]
        if source in blocked:
            continue
        language = row["source"]["language"]
        key = -int(order("select", source), 16)
        cell = cells[row["genre"], language]
        if len(cell) < QUOTA[language]:
            heapq.heappush(cell, (key, row))
        elif key > cell[0][0]:
            heapq.heapreplace(cell, (key, row))
    if len(cells) != 12 or any(len(cell) != QUOTA[lang] for (_, lang), cell in cells.items()):
        raise ValueError("Insufficient confirmation cases")
    for cell in cells.values():
        for _, r in cell:
            lang = r["source"]["language"]
            yield {
                **r,
                "group": group,
                "language": lang,
                "id": order("id", r["source"]["sha256"])[:16],
                "signal": signal(r["passage"], lang == "schinese") is not None,
            }


def confirm():
    register()
    private_root(AUDIT)
    blocked = {r["source"] for r in load("study")}
    blocked.update(r["source"]["sha256"] for r in load("recover"))
    rows = [*draw(load("fresh"), blocked, "selected"), *draw(load("extension"), blocked, "outside")]
    rows.sort(key=lambda r: order("mix", r["key"]))
    if (
        len({r["source"]["sha256"] for r in rows}) != 1080
        or len({r["id"] for r in rows}) != 1080
        or len({r["span"]["sha256"] for r in rows}) != 1080
    ):
        raise ValueError("Confirmation items are not disjoint")
    path = PRIVATE / "confirm.jsonl"
    save(path, rows)
    info = {
        "parent": PARENT,
        "queue": file_hash(path),
        "sources": {
            n: file_hash(PRIVATE / (n + ".jsonl")) for n in ("fresh", "recover", "extension")
        },
        "items": len(rows),
        "cells": dict(Counter(r["group"] + "/" + r["genre"] + "/" + r["language"] for r in rows)),
        "code": file_hash(FOLDER / "confirmation.py"),
        "thresholds": file_hash(PUBLIC / "thresholds.json"),
        "packets": {},
    }
    for i in range(3):
        packet = AUDIT / f"packet-{i}.jsonl"
        save(packet, [{"id": r["id"], "passage": r["passage"]} for r in rows[i::3]])
        info["packets"][packet.name] = file_hash(packet)
    same_or_new(path.with_suffix(".json"), canonical(info) + b"\n")
    same_or_new(PUBLIC / "confirmation.json", canonical(info) + b"\n")
    print(info["queue"], info["packets"])


if __name__ == "__main__":
    confirm()
