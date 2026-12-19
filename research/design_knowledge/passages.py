"""Replay announcement sampling locally. No source text is written to the public tree."""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict
from hashlib import sha256

from scripts.studio.field.pagination_frame import archive_path

from .audit import HERE, WORK, library, rank, read_table, require

PURPOSE = re.compile(
    r"\b(?:because|so that|in order to|the (?:idea|goal|reason|problem) (?:is|was)|"
    r"our (?:goal|intent|aim|hope)|we (?:hope|want(?:ed)?|felt|found|realized|noticed|think|"
    r"believe|decided|aimed)|to (?:encourage|discourage|allow|give|prevent|avoid|reduce|"
    r"address|make|increase|decrease|promote|reward|ensure|mitigate|help|solve|balance)|"
    r"too (?:strong|weak|difficult|hard|easy|powerful|slow|fast|confusing|expensive))\b",
    re.I,
)


def window(body, note, source):
    raw = body.encode()
    require(
        len(raw) == source.nbytes
        and sha256(raw).hexdigest() == note.digest == source.sha256
        and note.span.check(raw),
        "Source or excerpt digest mismatch",
    )
    return (
        raw[: note.span.start].decode()[-280:],
        raw[note.span.start : note.span.end].decode(),
        raw[note.span.end :].decode()[:280],
    )


def grade(pack):
    frame = json.loads((HERE / "passages.json").read_bytes())
    rows = read_table(HERE / "context.tsv", ["key", "group", "location", "retention", "judgment"])
    require([[k, g] for k, g, *_ in rows] == frame["keys"], "Context identifiers changed")
    require(len(rows) == len(set(k for k, *_ in rows)) == 60, "Incomplete sample")
    require(Counter(row[1] for row in rows) == {"cue": 40, "control": 20}, "Group counts changed")
    require(
        frame["matched"]
        == frame["cue"] + frame["control"]
        <= len(pack.changes)
        == frame["announcements"],
        "Invalid frame",
    )
    for k, _g, loc, ret, note in rows:
        require(k in pack.changes and len(note) > 10, "Missing explanation")
        require(loc in {"span", "context", "repair", "adjacent", "unknown"}, "Invalid location")
        if loc in {"span", "context"}:
            require(ret in {"omitted", "kept", "partial"}, "Missing retention grade")
        else:
            require(ret == "na", "Claim without rationale")
    return {key: (g, loc, ret, note) for key, g, loc, ret, note in rows}


def anchors(pack, readings):
    entries = json.loads((HERE / "anchors.json").read_bytes())
    indexed = {a["key"]: a for a in entries}
    require(len(indexed) == len(entries), "Repeated anchor")
    eligible = {k for k, (_, loc, *_) in readings.items() if loc in {"context", "span"}}
    require(
        {k for k, a in indexed.items() if a["role"] == "rationale"} == eligible,
        "Invalid rationale reference",
    )
    for key, item in indexed.items():
        require(
            key in readings and item["role"] in {"rationale", "condition", "previous"},
            "Unknown anchor",
        )
        require(
            bool(item.get("detail")) == (item["role"] != "rationale")
            and all(re.fullmatch(r"[0-9a-f]{64}", item[c]) for c in ["sha256", "intro_sha256"]),
            "Invalid detail or fingerprint",
        )
        source = pack.sources[pack.notes[key].source]
        span = pack.notes[key].span
        start, end = item["start"], item["end"]
        require(0 <= start <= span.start < span.end <= end <= source.nbytes, "Wrong byte range")
        require(0 < item["intro_end"] <= source.nbytes, "Wrong scope")
        inside = start == span.start and end == span.end
        if inside:
            require(item["sha256"] == span.sha256, "Changed span digest")
        if key in eligible:
            require(inside == (readings[key][1] == "span"), "Mislabeled context extent")
    return indexed


def verify_extent(raw, span, item):
    start, end = item["start"], item["end"]
    require(sha256(raw[start:end]).hexdigest() == item["sha256"], "Changed explanation")
    require(
        sha256(raw[: item["intro_end"]]).hexdigest() == item["intro_sha256"], "Changed introduction"
    )
    require(
        len(raw[start : span.start].decode()) <= 280 and len(raw[span.end : end].decode()) <= 280,
        "Oversized context",
    )


def frames(pack, checks=None):
    by_app = defaultdict(list)
    for key in pack.changes:
        by_app[pack.apps[key]].append(key)
    for app, keys in sorted(by_app.items()):
        path = archive_path(app) / "patch.json"
        if not path.exists():
            continue
        require(path.is_file() and not path.is_symlink(), "Invalid local page")
        page = json.loads(path.read_bytes())
        require(page["app"] == app and page["stream"] == "patch", "Announcement scope mismatch")
        rows = {(r["gid"], r["sha256"]): r["text"] for r in page["records"]}
        for key in keys:
            note = pack.notes[key]
            source = pack.sources[note.source]
            text = rows.get((source.gid, source.sha256))
            if text is not None:
                parts = window(text, note, source)
                if checks is not None and key in checks:
                    verify_extent(text.encode(), note.span, checks.pop(key))
                yield key, parts
    require(not checks, "Missing anchored document")


def select(pack, checks=None):
    hits, controls = {}, {}
    for key, parts in frames(pack, checks):
        group = hits if PURPOSE.search("".join(parts)) else controls
        group[key] = parts
    rows = {}
    for label, group, n in [("cue", hits, 40), ("control", controls, 20)]:
        for key in sorted(group, key=lambda k: rank("patch", k))[:n]:
            rows[key] = (label, group[key])
    order = sorted(rows, key=lambda k: rank("passage-read", k))
    return {
        "announcements": len(pack.changes),
        "matched": len(hits) + len(controls),
        "cue": len(hits),
        "control": len(controls),
        "keys": [[key, rows[key][0]] for key in order],
    }, [rows[key][1] for key in order]


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--draw", action="store_true")
    args = cli.parse_args()
    pack = library()
    checks = None if args.draw else anchors(pack, grade(pack))
    frame, windows = select(pack, checks)
    print({k: v for k, v in frame.items() if k != "keys"})
    require(len(windows) == 60, "Insufficient local announcement records")
    dest = HERE / "passages.json"
    output = json.dumps(frame, indent=2) + "\n"
    if args.draw:
        WORK.mkdir(exist_ok=True, parents=True)
        private = WORK / "patches.txt"
        require(
            not private.is_symlink() and private.resolve() == private.absolute(), "Invalid output"
        )
        with private.open("w") as f:
            for i, ((key, _), (left, core, right)) in enumerate(
                zip(frame["keys"], windows, strict=True), 1
            ):
                body = f"{left} <<{core}>> {right}"
                print(i, pack.notes[key].statement, " | ", " ".join(body.split()), file=f)
        private.chmod(0o600)
        if not dest.exists():
            dest.write_text(output)
    require(dest.read_text() == output, "Announcement draw changed")


if __name__ == "__main__":
    main()
