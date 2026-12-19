"""Write assignments before serving any study questions. Show only counts and file digests."""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from decimal import Decimal
from hashlib import sha256

from funatlas.flash import payload
from funatlas.studio.genres import LABELS
from funatlas.studio.reader import no_duplicates
from research.decision_evidence.formatting.privacy import hold
from research.decision_evidence.lab.library import Released
from research.decision_evidence.transfer.corpus import admissible

from .meter import WORK, digest, dispatch, save, usage

AUTHOR = """Write five varied English requests from independent game developers for help improving a prototype. Each request should stand alone in 36 to 70 words. Give a concrete situation or player behavior, one specific rule that must stay fixed and an intended experience. Ask for a design change. Stay in the supplied genre and broad setting. Use original mechanics or combinations. Do not name real games, mention research or ask for code. No leading solution, evaluation instructions, personal details, markdown or links. Return JSON with just a briefs array of five strings."""
SETTINGS = (
    "a beginner learning a system",
    "a mid-game tradeoff",
    "recovering from a mistake",
    "keeping a repeated action interesting",
)
VALUE = re.compile(r"(?<![\w.+\-/,])\d{1,5}(?:\.\d+)?(?![\w]|[.,/]\d)")
VERSION = re.compile(
    r"\b(?:patch|release|build|version|v)\s*\d|\b\d+[.]\d+[.]\d+|\b(?:19|20)\d\d\b", re.I
)


def parse(content):
    try:
        obj = json.loads(content, object_pairs_hook=no_duplicates)
    except (ValueError, RecursionError):
        return {}
    return obj if isinstance(obj, dict) else {}


def masked(text):
    if VERSION.search(text):
        return None
    matches = list(VALUE.finditer(text))
    if not matches:
        return None
    m = matches[-1]
    if sum(Decimal(x[0]) == Decimal(m[0]) for x in matches) != 1:
        return None
    return text[: m.start()] + "[amount]" + text[m.end() :], m[0]


def facts(book):
    rows: dict[str, list[dict[str, object]]] = {}
    titles = set()
    for k in sorted(
        book.allowed, key=lambda k: sha256(("funatlas-19-facts:" + k).encode()).digest()
    ):
        d = book.docs[k]
        g = d["genre"]
        n = len(rows.get(g, []))
        if (
            d["role"] != "developer"
            or d["app"] in titles
            or n == 20
            or d["app"] in {2666510, 1135810, 1622400}
        ):
            continue
        hit = masked(d["text"])
        if not hit or hold(d["text"]):
            continue
        card = book.card(k)
        if hold(card.game) or not admissible(card.game + " game"):
            continue
        cue, value = hit
        titles.add(d["app"])
        rows.setdefault(g, []).append(
            dict(
                id=f"{g}-{n:02}",
                genre=g,
                app=d["app"],
                game=card.game,
                date=card.date,
                cue=cue,
                value=value,
                key=k,
                document=d["document"],
            )
        )
    return [r for g in LABELS for r in rows[g]]


def batches():
    return {
        f"{g}-{i}": payload(
            AUTHOR, json.dumps(dict(genre=genre, setting=label)), limit=950, output="json_object"
        )
        for g, genre in LABELS.items()
        for i, label in enumerate(SETTINGS)
    }


def briefs(replies):
    rows = []
    seen = set()
    for batch, r in replies.items():
        prompts = parse(r.content).get("briefs")
        if r.finish != "stop" or not isinstance(prompts, list) or len(prompts) != 5:
            prompts = [None] * 5
        for i, text in enumerate(prompts):
            valid = (
                isinstance(text, str)
                and 50 < len(text) <= 650
                and text.isprintable()
                and text.casefold() not in seen
                and not hold(text)
                and not re.search(r"https?://|@|[<>{}]", text)
            )
            if valid:
                seen.add(text.casefold())
            rows.append(
                dict(
                    id=f"{batch}-{i}",
                    genre=batch.split("-")[0],
                    batch=batch,
                    text=text if valid else None,
                    request=r.input_sha256,
                )
            )
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--prepared", action="store_true")
    parser.add_argument("--one", action="store_true")
    args = parser.parse_args()
    tasks = batches()
    if args.one:
        first = next(iter(tasks))
        rep = dispatch("authors", {first: tasks[first]}, live=args.live, workers=1)
        print("valid", sum(x["text"] is not None for x in briefs(rep)), usage())
        return
    book = Released(prepared=args.prepared)
    try:
        a = facts(book)
    finally:
        book.close()
    save(WORK / "facts.json", a)
    print("A", len(a), Counter(r["genre"] for r in a), digest(a), flush=True)
    b = briefs(dispatch("authors", tasks, live=args.live))
    save(WORK / "briefs.json", b)
    print("B", len(b), sum(r["text"] is not None for r in b), digest(b), usage())
    save(WORK / "assigned.json", dict(facts=digest(a), briefs=digest(b), batches=digest(tasks)))


if __name__ == "__main__":
    main()
