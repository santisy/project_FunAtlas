"""Separate creator questions from the record keys used to assess supplemental retrieval."""

import csv
import json
import re
import sys
from hashlib import sha256

from .audit import PUBLIC, require, tsv
from .backfill import GENRES
from .depth_round import DEST

SEED = "funatlas:history:retrieval:1/"


def targets():
    games = {int(r["app"]): r for r in tsv(PUBLIC / "by-game.tsv")}
    batches = [
        json.loads((folder / "update.json").read_bytes())["observations"]
        for folder in (DEST.parent / "backfill", DEST)
    ]
    apps = set()
    index = 0
    for label in GENRES:
        for slot, source in enumerate((0, 1, 0, 1, 1)):
            rows = (r for r in batches[source] if games[r["app"]]["genre"] == label)
            available = (r for r in rows if r["app"] not in apps)
            item = min(available, key=lambda r: sha256((SEED + r["note"]["key"]).encode()).digest())
            app = item["app"]
            index += 1
            apps.add(app)
            yield dict(
                id=f"d{index:02d}",
                style="anonymous" if slot in {1, 2} else "named",
                title=games[app]["title"],
                statement=item["note"]["statement"],
                key=item["note"]["key"],
                batch=source + 1,
                genre=label,
                app=app,
            )


def phrases(text, title):
    words = re.findall(r"[a-z0-9]+", text.casefold().replace(title.casefold(), " "))
    return {tuple(words[i : i + 5]) for i in range(len(words) - 4)}


def questions():
    rows = []
    for row, target in zip(tsv(DEST / "questions.tsv"), targets(), strict=True):
        text = row["question"]
        title = target["title"]
        require(
            list(row) == ["id", "question"]
            and row["id"] == target["id"]
            and 10 <= len(text) <= 360
            and text.isprintable()
            and (
                title in text
                if target["style"] == "named"
                else title.casefold() not in text.casefold()
            )
            and not phrases(text, title).intersection(phrases(target["statement"], title))
            and target["key"] not in text.casefold(),
            "Invalid question or a copied phrase in " + target["id"],
        )
        rows.append({**target, "question": text})
    require(len(rows) == 25, "Incomplete supplemental test")
    return rows


if __name__ == "__main__":
    writer = csv.DictWriter(
        sys.stdout,
        ["id", "style", "title", "statement"],
        delimiter="\t",
        extrasaction="ignore",
        lineterminator="\n",
    )
    writer.writeheader()
    writer.writerows(targets())
