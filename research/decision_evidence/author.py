"""Generate short design requests in isolated contexts before opening new source material."""

from __future__ import annotations

import argparse
import re

from funatlas.flash import request_digest
from research.maker_workflows.architecture.overlap import ARCHIVE, hashes, matches

from .common import (
    GENRES,
    HERE,
    PILOT,
    WORK,
    ask,
    check,
    digest,
    fingerprint,
    parse,
    read,
    save,
    seal,
    sort_key,
)
from .meter import dispatch, display

AUTHOR = """You make games. Write six independent, short, specific requests you would send to a colleague during development. Invent a different fictional project for each assigned genre. Use the supplied setting as loose inspiration only. Describe an existing rule or interaction, something you notice or worry about, one concrete design constraint you want preserved, and a decision you genuinely need help with. Ask a direct question. Vary sentence structure, problem, granularity, player experience and stage of development. Let the maker choose the solution. Avoid repeated interactions, leading answers, real names, references to existing products, citations and instructions about how to respond. Each request must stand alone, in natural English, 35 to 65 words. Return a JSON object mapping the exact genre keys to six plain strings."""
SETTINGS = (
    "an overgrown observatory",
    "a floodplain at sunset",
    "a migrating theater",
    "a neighborhood food stall",
    "a storm on a gas giant",
    "a fleet of tiny boats",
    "a whistle-stop railway",
    "an abandoned shopping arcade",
    "a wind-powered village",
    "walkways above the forest",
    "a workshop for repairing toys",
    "a traveling orchestra",
    "a market under the ice",
    "a field station in a desert",
    "a floating post office",
    "a miniature neighborhood",
    "a rescue team in caverns",
    "a festival of colors",
    "a lighthouse in the fog",
    "a changing museum",
    "old rooftops at dawn",
    "a championship on wheels",
    "an undersea restaurant",
    "a backyard after the rain",
    "a lunar supply depot",
    "a distant mountain monastery",
    "a city of paper",
    "a club for ghosts",
    "a town with many canals",
    "a school for apprentices",
    "a radio station at night",
    "a very strange farm",
    "a garden of crystals",
    "a traveling circus",
    "a busy animal shelter",
    "a seaside souvenir stand",
)
TASKS = WORK / "briefs.json"


def assignments():
    return {
        f"b{i:02d}": ask(
            AUTHOR,
            {"setting": setting, "genre_keys": sorted(GENRES, key=lambda g: sort_key(setting, g))},
            1200,
        )
        for i, setting in enumerate(SETTINGS, 1)
    }


def decode(replies, earlier):
    rows = {}
    for b, reply in replies.items():
        data = parse(reply)
        for genre in GENRES:
            q = data.get(genre)
            if not (
                type(q) is str
                and 15 <= len(q.split()) <= 115
                and len(q) <= 850
                and "?" in q
                and not re.search(r"https?:|@|[\x00-\x1f<>]", q)
            ):
                q = ""
            rows[f"{b}-{genre}"] = dict(batch=b, genre=genre, question=q)
    overlap = matches(rows, earlier)
    for key, row in rows.items():
        if not row["question"]:
            row["status"] = "missing"
            continue
        hit = overlap[key]
        row["status"] = "overlap" if any(h["exact"] or h["near"] for h in hit.values()) else "ok"
    return rows, overlap


def run(live=False):
    requests = assignments()
    check(len(requests) == len(set(SETTINGS)) == 36, "Assignment count changed")
    earlier = read(ARCHIVE)["hashes"]
    for example in read(PILOT / "decisions.json"):
        k, grams = hashes(example["question"])
        earlier[k] = grams
    pilot = {p.name: fingerprint(p) for p in sorted(PILOT.glob("*")) if p.is_file()}
    print(
        "Before authors",
        seal(
            "01-before-briefs",
            protocol=fingerprint(HERE / "protocol.md"),
            source=fingerprint(HERE / "author.py"),
            development=pilot,
            earlier=digest(earlier),
            requests={b: request_digest(r) for b, r in requests.items()},
        ),
        flush=True,
    )
    rows, overlap = decode(dispatch("author", requests, live=live), earlier)
    save(TASKS, rows)
    save(WORK / "overlap.json", overlap)
    n = sum(r["status"] == "ok" for r in rows.values())
    print("Briefs", len(rows), n, "available. Compared with", len(earlier), "earlier fingerprints")
    print(
        "After authors",
        seal("02-briefs", briefs=digest(rows), overlap=digest(overlap), available=n),
    )
    display()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--live", action="store_true")
    run(cli.parse_args().live)
