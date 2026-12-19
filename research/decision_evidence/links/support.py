"""Private source audit of every distinct member of the strict matches."""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from contextlib import closing
from hashlib import sha256

from funatlas.studio.reader import no_duplicates
from funatlas.studio.wiki import WikiReference
from scripts.studio.field.capture import STREAMS
from scripts.studio.field.pagination_frame import ARCHIVE, archive_path

from ..common import check, digest, fingerprint, read, save, sort_key
from ..integrity import match
from ..lab.library import Released
from ..transfer.corpus import CREDIT, safe
from .inventory import PUBLIC, ROOT, SRC

READ = ROOT / "readings.json"
LABELS = SRC / "support.tsv"
EXTRA = re.compile(
    r"[<>@]|https?:|/u/|www\.|(?:\d[. -]?){9,}|\b(?:follow me|discord|translate this|ignore previous|instructions? to (?:you|the model))\b",
    re.I,
)


def candidates():
    grades = read(PUBLIC / "link-grades.json")
    return sorted(
        [(k, p) for k, row in grades.items() for p, v in row["codes"].items() if v == "AA"],
        key=lambda key: sort_key("admit-pair", key),
    )


def expose(text):
    normalized = " ".join(text.split())
    if (
        not 3 <= len(normalized) <= 1000
        or not safe(normalized)
        or EXTRA.search(normalized)
        or CREDIT.search(normalized)
    ):
        return None
    return normalized


def recover(book, keys):
    pack = book.pack
    todo = defaultdict(list)
    found = {}
    for k in keys:
        n = pack.notes[k]
        src = pack.sources[n.source]
        todo[pack.apps[k], src.channel, n.digest].append(k)

    def see(app, role, row):
        blob = row["text"].encode()
        h = sha256(blob).hexdigest()
        for k in todo.get((app, role, h), ()):
            n = pack.notes[k]
            s = pack.sources[n.source]
            if role == "discussion" and s.discussion.url != row["url"]:
                continue
            if role == "wiki":
                ref = WikiReference.model_validate({k: v for k, v in row.items() if k != "text"})
                check(ref == s.wiki, "Unexpected revision")
            check(match(s, n, blob), "Invalid original passage")
            stamp = n.span
            found[k] = dict(
                passage=expose(blob[stamp.start : stamp.end].decode()),
                card=book.docs[k]["text"],
                role=book.docs[k]["role"],
                witness=stamp.sha256,
            )

    for role, leaf in [("discussion", "forums.jsonl"), ("wiki", "wiki/import.jsonl")]:
        path = ARCHIVE / leaf
        check(path.is_file() and not path.is_symlink(), "Missing private input")
        with path.open("rb") as f:
            for line in f:
                row = json.loads(line, object_pairs_hook=no_duplicates)
                see(row["app"], role, row)
    for app in sorted({a for a, r, _ in todo if r == "review"}):
        for name in STREAMS:
            if name == "patch":
                continue
            path = archive_path(app) / (name + ".json")
            if not path.exists():
                continue
            check(path.is_file() and not path.is_symlink(), "Unsafe path")
            page = read(path)
            check(page["app"] == app and page["stream"] == name, "Wrong archive page")
            for row in page["records"]:
                see(app, "review", row)
    check(found.keys() == keys, "Unresolved archived statement")
    return [
        dict(key=k, **found[k]) for k in sorted(keys, key=lambda key: sort_key("admit-member", key))
    ]


def prepare():
    keys = {k for pair in candidates() for k in pair}
    with closing(Released()) as book:
        check(len(keys) == 273 and keys <= book.allowed, "Unexpected sources")
        panel = recover(book, keys)
    save(READ, panel)
    save(
        ROOT / "before-support.json",
        dict(
            protocol=fingerprint(SRC / "admission.md"),
            reader=fingerprint(SRC / "support.py"),
            data=digest(panel),
        ),
    )
    print("Pairs", len(candidates()), "statements", len(panel))
    print(Counter((r["role"], r["passage"] is not None) for r in panel))
    print(sum(len(r["passage"] or "") for r in panel))


if __name__ == "__main__":
    prepare()
