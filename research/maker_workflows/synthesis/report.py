"""Make an offline study reader from the inspected public export."""

import argparse
import base64
from hashlib import sha256
from pathlib import Path

from . import audit
from .cohort import HERE, ROOT, canonical, read, require


def b64(data):
    return base64.b64encode(data).decode("ascii")


def svg(name):
    return "data:image/svg+xml;base64," + b64((Path("brand") / (name + ".svg")).read_bytes())


def compressed(data):
    """The full receipts and uncited leads remain in the audit download."""
    used = set()
    for groups in data["ranking"].values():
        for v in groups.values():
            used.add(v["target"])
            for a in "ABKL":
                used.update(v[a] if a != "B" else v[a][:1])
    for group in data["public_maker"].values():
        for answer in group.values():
            used.update(answer["keys"])
            used.update(answer["window"])
    for group in data["designs"].values():
        for answer in group.values():
            used.update(answer["keys"])
    for panel in data.get("matched_keys", {}).values():
        for keys in panel.values():
            used.update(keys)
    for keys in data.get("wide_keys", {}).values():
        used.update(keys)
    for group in data.get("reviews", {}).get("changes", {}).values():
        for r in group.values():
            used.update(r["keys"])
    fields = (
        "edition",
        "corpus",
        "usage",
        "locks",
        "tasks",
        "ranking",
        "target_writer",
        "readers",
        "public_maker",
        "selection",
        "by_lane",
        "designs",
        "design",
        "edits",
        "revised",
        "timing",
        "matched_keys",
        "matched_answers",
        "wide_keys",
        "wide_picks",
        "reviews",
        "reasons",
        "wide_answers",
        "volume",
        "screening",
    )
    return {
        **{k: data[k] for k in fields if k in data},
        "notes": {k: data["notes"][k] for k in sorted(used)},
    }


def render(data, scores):
    require(audit.assess(data) == scores, "Verify results before rendering")
    source = (HERE / "reader.html").read_text()
    script = (HERE / "reader.js").read_text()
    view = compressed(data)
    content = (
        canonical(dict(data=view, results=scores))
        .decode()
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )
    values = dict(
        STYLE=(HERE / "reader.css").read_text(),
        LOGO=svg("funatlas-wordmark"),
        POT=svg("funatlas"),
        ICON=svg("favicon"),
        CODE=script,
        SECURITY=b64(sha256(script.encode()).digest()),
        EVIDENCE=content,
    )
    for key, value in values.items():
        tag = "@@" + key + "@@"
        require(tag in source, "Missing report slot " + key)
        source = source.replace(tag, value)
    return source


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--draft", action="store_true")
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    if args.draft:
        preview = read(ROOT / "preview.json")
        data = preview["data"]
        scores = audit.assess(data)
    else:
        data = read(ROOT / "published/evidence.json")
        scores = read(ROOT / "published/scores.json")
    out = args.out or ROOT / "reader.html"
    out.write_text(render(data, scores), encoding="utf8")
    print(out.name, out.stat().st_size)
