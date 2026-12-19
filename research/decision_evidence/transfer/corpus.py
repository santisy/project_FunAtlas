"""Project the immutable release and select new anchors. Only released paraphrases may leave."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from pathlib import Path

from research.data_recovery.news_inventory import safe
from research.design_knowledge.audit import library

from ..common import GENRES, WORK, check, digest, fingerprint, read, save, seal, sort_key
from ..frame import FRAME, earlier

HERE = Path(__file__).parent
ROOT = WORK / "transfer"
LIB = ROOT / "corpus.json"
DRAW = ROOT / "draw.json"
CREDIT = re.compile(
    r"\b(?:thx|ty|thanks?|credits?|kudos|gratitude|special mention|appreciation|"
    r"courtesy of|shout[- ]?out|(?:found|flagged|contributed|submitted|reported|provided|"
    r"suggested|made|pointed out|discovered|inspired|fixed) by|user(?:name)?s?|"
    r"(?:created|credited) to|credit to|twitter|twitch|telegram|patreon)\b"
    r"|@[^\s]+|[\w.-]+\.(?:org|com|net|gg|io|dev)\b|\b[a-zA-Z]+[0-9]+[a-zA-Z]+[0-9]+[a-zA-Z]*\b",
    re.I,
)


def admissible(text):
    return type(text) is str and 5 <= len(text) <= 500 and safe(text) and not CREDIT.search(text)


def catalog(pack):
    return {
        k: dict(
            text=pack.notes[k].statement,
            app=pack.apps[k],
            genre=pack.genres[pack.apps[k]],
            source=pack.notes[k].digest,
            phase=pack.changes[k].phase,
            operator=pack.changes[k].operator,
            allowed=bool(admissible(pack.notes[k].statement)),
        )
        for k in sorted(pack.changes)
    }


def assign(records, excluded):
    by_genre = defaultdict(list)
    for k, r in records.items():
        if r["allowed"] and r["app"] not in excluded:
            by_genre[r["genre"]].append(k)
    taken = set(excluded)
    result = {"R": [], "C": []}
    for group, limit in [("R", 40), ("C", 24)]:
        for g in GENRES:
            count = 0
            for k in sorted(by_genre[g], key=lambda k: sort_key("transfer-" + group, k)):
                app = records[k]["app"]
                if app not in taken:
                    result[group].append(k)
                    count += 1
                    taken.add(app)
                if count == limit:
                    break
    check(len(taken) == len(excluded) + sum(map(len, result.values())), "Title leakage")
    return {
        group: sorted(keys, key=lambda k: sort_key("transfer-order", k))
        for group, keys in result.items()
    }


def main():
    seal(
        "t01-plan",
        plan=fingerprint(HERE / "plan.md"),
        source=fingerprint(HERE / "corpus.py"),
        previous=fingerprint(FRAME),
    )
    pack = library()
    docs = catalog(pack)
    excluded = earlier(pack) | {r["app"] for r in read(FRAME).values()}
    ids = assign(docs, excluded)
    save(LIB, docs)
    save(DRAW, ids)
    print(seal("t02-anchor-draw", records=digest(docs), anchors=digest(ids)))
    print("Corpus", len(docs), "eligible for model", sum(r["allowed"] for r in docs.values()))
    for group, keys in ids.items():
        print(group, len(keys), Counter(docs[k]["genre"] for k in keys))


if __name__ == "__main__":
    main()
