"""Verify archived sources and export locally scoped illustrations. No quotes or source bodies."""

from __future__ import annotations

from contextlib import closing
from hashlib import sha256

from research.design_knowledge.passages import window

from ..common import check, digest, fingerprint, read, save
from ..context import extent, source_text
from ..lab.library import Inspect, Released
from .audit import OUT, SRC, normalize
from .boundaries import ready
from .privacy import hold


def compile_examples(book):
    grades = read(SRC / "scope.json")
    data = read(OUT / "formatting.json")["rows"]
    extra = [row.split("\t") for row in (SRC / "review.tsv").read_text().splitlines()]
    records = []
    for (idx, code, reading), (n, zone, scope, detail, limit) in zip(ready(), extra, strict=True):
        key = reading["key"]
        row = grades[n]
        check(
            idx == int(n) and row["key"] == key and row["document"] == data[key]["document"],
            "Bad id",
        )
        missing = None in row["fragments"]
        check(missing == (zone == "hold"), "Wrong scope status")
        if missing:
            check(limit == detail == "-", "Held illustration")
            continue
        check(not any(map(hold, (detail, limit, scope))), "Possible byline")
        note = book.pack.notes[key]
        source = book.pack.sources[note.source]
        record = book.open(Inspect(key=key), book.available()).model_dump()
        check(record["context"] is None, "Overlapping comparison")
        doc, _ = source_text(book.pack, key)
        parts = window(doc, note, source)
        check(digest(parts) == data[key]["original"], "Source changed")
        check([normalize(s, "cautious") for s in parts] == reading["visible"], "Reading changed")
        raw = doc.encode()
        check(sha256(raw).hexdigest() == row["document"], "Wrong article")
        a = note.span.start - len(parts[0].encode())
        b = note.span.end + len(parts[2].encode())
        lo, hi = dict(
            before=(a, note.span.start),
            span=(note.span.start, note.span.end),
            after=(note.span.end, b),
        )[zone]
        check(0 <= a <= lo < hi <= b <= len(raw), "Empty excerpt")
        addition = dict(
            kind={"D": "motive", "B": "boundary", "P": "prior"}[code],
            scope=scope,
            limit=limit,
            detail=detail,
            heading=extent(doc[:250].encode()),
            context=extent(raw[a:b], a),
            witness=dict(zone=zone, **extent(raw[lo:hi], lo)),
        )
        record_id = digest(["local-reading-1", idx, record["source"], addition])
        records.append(
            dict(
                position=idx,
                group=reading["group"],
                source=record,
                addition=addition,
                receipt=record_id,
            )
        )
    return dict(
        inputs={
            n: fingerprint(SRC / n)
            for n in (
                "scope.json",
                "review.md",
                "review.tsv",
                "labels.json",
                "publish.py",
                "boundaries.py",
            )
        },
        records=records,
    )


if __name__ == "__main__":
    with closing(Released()) as book:
        packet = compile_examples(book)
        save(OUT / "format-examples.json", packet)
        print("Illustrations", len(packet["records"]))
