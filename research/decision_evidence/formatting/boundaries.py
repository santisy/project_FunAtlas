"""Locate additional scope statements while retaining all prior masked grades."""

from __future__ import annotations

import re

from research.design_knowledge import passages
from research.design_knowledge.audit import library

from ..common import check, digest, fingerprint, read, save
from ..context import source_text
from .audit import SLOTS, SRC, allowed, normalize
from .privacy import hold

SCOPE = re.compile(
    r"\b(?:alpha|beta|experimental|demo|preview|optional|development|workshop|test server|prototype|testing|temporarily|branch|planned|public test|in progress)\b",
    re.I,
)


def ready():
    check(
        read(SRC / "labels.json")
        == {k: fingerprint(SRC / k) for k in ("privacy.json", "reading.tsv")},
        "Changed first reading",
    )
    initial = read(SRC / "lock.json")
    check(initial["sheet"] == fingerprint(SLOTS), "Different reading")
    labels = [line.split("\t") for line in (SRC / "reading.tsv").read_text().splitlines()]
    return [
        (int(i), s, item) for (i, s, _), item in zip(labels, read(SLOTS), strict=True) if s in "DBP"
    ]


def scope_chart():
    pack = library()
    summary = {}
    for i, status, row in ready():
        k = row["key"]
        n = pack.notes[k]
        text, _ = source_text(pack, k)
        parts = passages.window(text, n, pack.sources[n.source])
        check([normalize(s, "cautious") for s in parts] == row["visible"], "Different source")
        data = normalize(text, "cautious")
        snippets = [data[:175]]
        for m in SCOPE.finditer(data):
            snippets.append(data[max(0, m.start() - 45) : m.end() + 48])
        clean = [x if allowed(x) and not hold(x) else None for x in snippets]
        summary[str(i)] = dict(
            key=k, document=n.digest, fragments=[digest(s) if s else None for s in clean]
        )
        print(
            i,
            pack.catalog[pack.apps[k]].title,
            status,
            row["group"],
            n.span.start,
            len(text.encode()),
        )
        for line in dict.fromkeys(clean):
            print(" ", line or "WITHHELD")
    return summary


if __name__ == "__main__":
    save(SRC / "scope.json", scope_chart())
