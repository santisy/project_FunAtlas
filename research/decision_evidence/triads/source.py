"""Check the archive-only strict triple and a declared formatting sensitivity."""

from __future__ import annotations

import re
from hashlib import sha256

from scripts.studio.field.pagination_frame import archive_path

from ..common import check, digest, fingerprint, read, save
from ..frame import visible
from ..links.support import expose
from .frame import BASE, CHANGES, OUT, SRC, combinations, labels


def inspect(card):
    path = archive_path(card["app"]) / "patch.json"
    check(path.is_file() and not path.is_symlink(), "Missing update file")
    page = read(path)
    body = [
        x for x in page["records"] if sha256(x["text"].encode()).hexdigest() == card["document"]
    ]
    check(
        page["app"] == card["app"]
        and len(body) == 1
        and card["link"].endswith("/" + str(body[0]["gid"])),
        "Developer update mismatch",
    )
    raw = body[0]["text"].encode()
    span = card["original_span"]
    lo, hi = span["start"], span["end"]
    part = raw[lo:hi]
    check(sha256(part).hexdigest() == span["sha256"], "Wrong developer passage")
    sections = [
        raw.splitlines()[0].decode(),
        raw[:lo].decode()[-280:],
        part.decode(),
        raw[hi:].decode()[:280],
    ]
    summary = dict(document=card["document"], span=span, sections=digest(sections))
    for field, normalize in (
        ("literal", lambda t: t),
        ("study", visible),
        ("paragraph", lambda t: visible(re.sub(r"\[/?p\]", " ", t))),
    ):
        shown = [normalize(s) for s in sections if s.strip()]
        summary[field] = dict(
            passed=[bool(expose(x)) for x in shown], whole=bool(expose(" ".join(shown)))
        )
        if all(summary[field]["passed"]) and summary[field]["whole"] and field == "paragraph":
            for section in dict.fromkeys(shown):
                print(section)
    return summary


def audit():
    sheets = [labels(x) for x in ("rule", "player", "joint")]
    cases = read(CHANGES)
    findings = {}
    for p in combinations(read(BASE), cases):
        k = p["change"]
        if all(m[p[s], k] == "S" for m, s in zip(sheets, ("rule", "player", "joint"), strict=True)):
            findings[k] = inspect(cases["eligible"][k])
    return dict(
        labels=fingerprint(SRC / "joint.json"),
        procedure=fingerprint(SRC / "source.py"),
        scope=fingerprint(SRC / "format.md"),
        findings=findings,
    )


if __name__ == "__main__":
    result = audit()
    print(result["findings"])
    save(OUT / "triad-source.json", result)
