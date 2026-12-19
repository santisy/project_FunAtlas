"""Make a private side-by-side worksheet from the sealed, masked reading."""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from contextlib import closing

from ..common import check, digest, fingerprint, read, save
from ..formatting.privacy import hold
from ..lab.library import Released
from ..links.support import expose, recover
from ..replay import load
from .queue import worksheet
from .source import DATA, FRAME, SKIP, SOURCE, TEMP, identity, visible
from .tally import analyze

PRIVATE = TEMP / "audit.json"
PUBLIC = SOURCE / "scope-order.json"


def wiki_ok(text):
    if not text:
        return False
    value = unicodedata.normalize("NFKC", text)
    return not (SKIP.search(value) or hold(value) or not expose(value))


def prepare():
    data = load("review-results")
    check(data == analyze(load), "Results changed before audit")
    ranks = load("review-ranks")
    pieces = ranks["candidates"]
    rows = worksheet(data, pieces)
    check(fingerprint(FRAME) == ranks["inputs"]["frame"], "Private source changed")
    raw = [v for _, v in sorted(read(FRAME)["items"].items())]
    check(len(raw) == len(pieces), "Source count changed")

    def span(i):
        p = raw[i]
        text = p["text"]
        check(visible(text), "Do not expose failed review")
        check(
            dict({k: v for k, v in p.items() if k != "text"}, characters=len(text)) == pieces[i]
            and identity(text, p["span"]["start"]) == p["span"],
            "Span mismatch",
        )
        return text

    keys = {r["rule"] for r in rows} | {pieces[r["original"]]["anchor"] for r in rows}
    with closing(Released()) as book:
        check(keys <= book.allowed, "Hidden record")
        records = {r["key"]: r for r in recover(book, keys)}
        provenance = {}
        for r in rows:
            q = r["rule"]
            ref = book.pack.sources[book.pack.notes[q].source].wiki
            check(
                re.fullmatch(r"https://en.wikipedia.org/w/index[.]php[?]oldid=\d+", ref.url),
                "Citation drift",
            )
            provenance[q] = dict(
                revision=ref.revision,
                page=ref.pageid,
                witness=records[q]["witness"],
                app=ref.app,
                blocked=not wiki_ok(records[q]["passage"]),
            )
    packets = []
    for r in rows:
        q = r["rule"]
        a = pieces[r["original"]]
        n = records[a["anchor"]]
        original = span(r["original"])
        check(
            n["witness"] == a["span"]["sha256"] and expose(original) == n["passage"],
            "Archived source drift",
        )
        check(n["role"] == "player" and records[q]["role"] == "rule", "Misassigned source")
        packets.append(
            dict(
                rule=records[q]["card"],
                wiki=None if provenance[q]["blocked"] else records[q]["passage"],
                summary=n["card"],
                anchor=original,
                more=[span(i) for i in r["selected"]],
            )
        )
    save(PRIVATE, packets)
    save(
        PUBLIC,
        dict(
            plan=fingerprint(SOURCE / "followup.md"),
            reader=fingerprint(SOURCE / "scope.py"),
            queue=fingerprint(SOURCE / "queue.py"),
            votes=fingerprint(SOURCE / "reviewed.json"),
            result=fingerprint(DATA / "review-results.json"),
            order=digest(rows),
            view=fingerprint(PRIVATE),
            sources=provenance,
        ),
    )
    print(
        "Pairs",
        len(rows),
        "rules",
        len(provenance),
        "held rules",
        sum(r["blocked"] for r in provenance.values()),
    )
    print("Additional passages", Counter(len(p["more"]) for p in packets))


if __name__ == "__main__":
    prepare()
