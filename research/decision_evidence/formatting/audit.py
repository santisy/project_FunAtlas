"""Compare allowed formatting on exact source windows. No external calls."""

from __future__ import annotations

import argparse
import re
import unicodedata

from research.design_knowledge import passages

from .. import frame
from ..common import HERE, WORK, check, digest, fingerprint, read, save, sort_key
from ..links.support import EXTRA
from ..transfer.corpus import CREDIT, safe

SRC = HERE / "formatting"
OUT = HERE / "evidence"
TEMP = WORK / "formatting"
POLICIES = ("literal", "study", "paragraph", "cautious")
PARA = re.compile(r"\[/?p\]", re.I)
SLOTS = TEMP / "reading.json"


def normalize(text, variant):
    # Normalize presentation only. Original data and offsets remain untouched.
    if variant == "literal":
        return " ".join(text.split())
    if variant == "study":
        return frame.visible(text)
    if variant in ("paragraph", "cautious"):
        return frame.visible(PARA.sub(" ", text))
    if variant == "compact":
        return " ".join(frame.FORMAT.sub("", PARA.sub("", text)).split())
    raise ValueError("Unknown policy")


def allowed(text):
    return all(
        safe(value) and not EXTRA.search(value) and not CREDIT.search(value)
        for value in (text, unicodedata.normalize("NFKC", text))
    )


def check_parts(parts, policy):
    left, span, right = content = [normalize(s, policy) for s in parts]
    if not 10 <= len(span) <= 1600 or not allowed(span):
        return 0
    if not all(allowed(s) for s in [left, right, " ".join(content)]):
        return 1
    if policy == "compact" and not allowed("".join(content)):
        return 1
    return 2


def score(parts, statement):
    if not allowed(statement):
        return dict.fromkeys(POLICIES, 0)
    result = {k: check_parts(parts, k) for k in POLICIES[:-1]}
    result["cautious"] = min(result["paragraph"], check_parts(parts, "compact"))
    return result


def roster(rows):
    selected = {}
    used = set()
    for pool, keep in [("recovered", False), ("retained", True)]:
        n = 0
        for k in sorted(rows, key=lambda s: sort_key(f"format-{pool}", s)):
            row = rows[k]
            if (
                row["seen"]
                or row["app"] in used
                or row["cautious"] != 2
                or (row["study"] == 2) != keep
            ):
                continue
            selected[k] = pool
            used.add(row["app"])
            n += 1
            if n == 40:
                break
    return [(k, selected[k]) for k in sorted(selected, key=lambda v: sort_key("format-joint", v))]


def private():
    pack = passages.library()
    seen = frame.earlier(pack)
    for name in ("context-sample", "link-grades"):
        seen.update(r["app"] for r in read(OUT / (name + ".json")).values())
    seen.update(read(WORK / "transfer" / "previous-apps.json"))
    for name in ("decisions", "context-pairs"):
        for row in read(OUT / (name + ".json")).values():
            seen.update(row.get(key) for key in ("app", "first_app"))
    seen.discard(None)
    rows = {}
    readings = {}
    for k, parts in passages.frames(pack):
        n = pack.notes[k]
        app = pack.apps[k]
        status = score(parts, n.statement)
        old = bool(frame.prepare(parts, n.span.start) and safe(n.statement))
        rows[k] = dict(
            app=app,
            document=n.digest,
            span=n.span.sha256,
            seen=app in seen,
            prior=old,
            tags=[len(PARA.findall(s)) for s in parts],
            original=digest(parts),
            **status,
        )
        if status["cautious"] == 2:
            readings[k] = dict(note=n.statement, visible=[normalize(s, "paragraph") for s in parts])
    missing = sorted(set(pack.changes) - set(rows))
    check(
        len(rows) == 2345 and missing == read(OUT / "integrity.json")["unmatched"],
        "Different source inventory",
    )
    entries = [dict(key=k, group=g, **readings[k]) for k, g in roster(rows)]
    save(SLOTS, entries)
    save(OUT / "formatting.json", dict(missing=missing, rows=rows))
    save(
        SRC / "lock.json",
        dict(
            plan=fingerprint(SRC / "plan.md"),
            code=fingerprint(SRC / "audit.py"),
            sheet=fingerprint(SLOTS),
            exclusions=digest(sorted(seen)),
            rows=fingerprint(OUT / "formatting.json"),
            reading=[dict(key=r["key"], receipt=digest(r)) for r in entries],
        ),
    )
    print("Frozen source windows", len(rows), "masked readings", len(entries))


def show():
    check(fingerprint(SLOTS) == read(SRC / "lock.json")["sheet"], "Changed selection")
    for idx, row in enumerate(read(SLOTS), 1):
        a, b, c = row["visible"]
        check(all(allowed(t) for t in [a, b, c, row["note"]]), "Text screen changed")
        print(idx, row["note"])
        print(" <", a)
        print(" =", b)
        print(" >", c)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=["freeze", "read"])
    if cli.parse_args().mode == "freeze":
        private()
    else:
        show()
