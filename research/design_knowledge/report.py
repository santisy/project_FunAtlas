"""Build a portable casebook. Only the v0.5 snapshot and reviewed public files are read."""

from __future__ import annotations

import base64
import json
from collections import Counter
from html import escape

from . import audit, casebook, passages
from .audit import HERE, WORK, require

BASENAME = "FunAtlas-Design-Knowledge"


def prepare():
    pack = audit.library()
    data = casebook.build(pack)
    grades = passages.grade(pack)
    assessment = audit.report(pack)
    draw = audit.sample(audit.strata(pack))
    rows = audit.read_table(HERE / "readings.tsv", ["key", "label"])
    judgments = [
        dict(**casebook.note_record(pack, k), group=draw[k], grade=label) for k, label in rows
    ]
    context = [
        dict(**casebook.note_record(pack, k), group=g, location=loc, retention=ret, reading=why)
        for k, (g, loc, ret, why) in grades.items()
    ]
    summary = Counter((g, loc, ret) for g, loc, ret, _ in grades.values())
    checks = ((g, loc, ret, n) for (g, loc, ret), n in sorted(summary.items()))
    return {
        **data,
        "counts": assessment,
        "statements": judgments,
        "changes": context,
        "breakdown": [list(t) for t in checks],
    }


def html(data):
    words = (HERE / "viewer.html").read_text()
    img = base64.b64encode((HERE.parents[1] / "brand/funatlas.svg").read_bytes()).decode()
    for token, body in [
        ("@@MARK@@", "data:image/svg+xml;base64," + img),
        ("@@STYLE@@", (HERE / "style.css").read_text()),
        (
            "@@BOOK@@",
            json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c"),
        ),
        ("@@CODE@@", (HERE / "viewer.js").read_text()),
        ("@@SNAPSHOT@@", escape(data["snapshot"][:12])),
    ]:
        require(words.count(token) == 1, "Malformed report template")
        words = words.replace(token, body)
    return words


if __name__ == "__main__":
    WORK.mkdir(exist_ok=True, parents=True)
    result = prepare()
    (WORK / (BASENAME + ".json")).write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    )
    (WORK / (BASENAME + ".html")).write_text(html(result))
    print(WORK / (BASENAME + ".html"))
