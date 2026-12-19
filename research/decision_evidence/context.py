"""Join a reviewed subset of additional facts to immutable announcements. Keep raw bytes private."""

from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
from typing import Any

from funatlas.studio.pack import Pack
from research.design_knowledge import passages
from research.design_knowledge.audit import library
from scripts.studio.field.pagination_frame import archive_path

from .common import HERE, REVISION, check, digest, fingerprint, read, save, seal
from .extraction import KINDS, RESULTS
from .frame import FRAME, STUDY, ZONES, locate, prepare, visible
from .reading import grades, secondary
from .transfer.corpus import admissible

DECISIONS = HERE / "annotations/context-decisions.tsv"
SCOPES = HERE / "annotations/scope.tsv"
CONTEXT = HERE / "context.json"


def extent(data, start=0):
    return dict(start=start, end=start + len(data), sha256=sha256(data).hexdigest())


def scope_index():
    selected = {}
    for line in SCOPES.read_text(encoding="utf8").splitlines():
        i, scope, limit = line.split("\t")
        check(int(i) not in selected and scope and limit, "Incomplete scope")
        selected[int(i)] = dict(scope=scope, limit=limit)
    return selected


def source_text(pack, key):
    note = pack.notes[key]
    source = pack.sources[note.source]
    app = pack.apps[key]
    path = archive_path(app) / "patch.json"
    check(path.is_file() and not path.is_symlink(), "Private source unavailable")
    data = read(path)
    check(data["app"] == app and data["stream"] == "patch", "Wrong archive")
    texts = {
        x["text"] for x in data["records"] if (x["gid"], x["sha256"]) == (source.gid, source.sha256)
    }
    check(len(texts) == 1, "Unmatched announcement")
    text = texts.pop()
    parts = passages.window(text, note, source)
    return text, prepare(parts, note.span.start)


def evidence(text, frame, w):
    """Bind the entire inspected paragraph and the distinct location of a branch or release."""
    payload = text.encode()
    piece = "".join(frame["raw"][zone] for zone in ZONES).encode()
    start = frame["start"]
    check(payload[start : start + len(piece)] == piece, "Different context")
    quote = payload[w["start"] : w["end"]].decode()
    check(locate(frame, "window", w["zone"], visible(quote)) == w, "Unbound witness")
    return dict(context=extent(piece, start), witness=w, heading=extent(text[:250].encode()))


def review(pack):
    study, raw_rows, outputs = read(STUDY), read(FRAME), read(RESULTS)
    keys = [k for k in sorted(study["study"]) if outputs[k]["window"]["status"] == "supported"]
    grades_by_row = grades(DECISIONS, len(keys), ("keep", "hold", "drop"))
    first = secondary()
    scopes = scope_index()
    selected = []
    for i, k in enumerate(keys, 1):
        mark, reason = grades_by_row[i]
        item = outputs[k]["window"]
        note = pack.notes[k]
        previous = first.get((k, "window"))
        result = dict(
            row=i,
            key=k,
            decision=mark,
            reason=reason,
            kind=item["kind"],
            previous_read=previous[0] if previous else None,
            document=note.digest,
            statement=digest(note.statement),
            proposed=digest(item["detail"]),
        )
        check((mark == "keep") == (i in scopes), "Scope and verdict differ")
        if mark == "keep":
            check(not previous or previous[0] == "yes", "Earlier disagreement is unresolved")
            text, window = source_text(pack, k)
            check(
                all(raw_rows[k][name] == value for name, value in window.items())
                and note.digest == raw_rows[k]["document"]
                and note.statement == raw_rows[k]["note"],
                "Mismatched study record",
            )
            check(admissible(item["detail"]), "Uncleared paraphrase")
            result["attachment"] = dict(
                **scopes[i], detail=item["detail"], **evidence(text, window, item["witness"])
            )
            if i == 40:
                pos = text.index("preview build")
                excerpt = text[pos : pos + 110]
                check("beta branch" in excerpt, "Missing preview scope")
                result["attachment"]["branch"] = extent(excerpt.encode(), len(text[:pos].encode()))
            if i == 36:
                check(
                    "50 Arete" in text
                    and "100 for the player"
                    in visible(window["raw"]["after"] + window["raw"]["span"]),
                    "Missing cost example",
                )
        selected.append(result)
    return dict(edition=REVISION, entries=selected)


def validate(pack, data):
    rows = data["entries"]
    decisions = grades(DECISIONS, 43, ("keep", "hold", "drop"))
    scopes = scope_index()
    check(
        data["edition"] == pack.revision == REVISION
        and len(rows) == len(decisions)
        and [x["key"] for x in rows] == sorted({x["key"] for x in rows}),
        "Bad review edition or order",
    )
    accepted = {}
    for i, row in enumerate(rows, 1):
        k = row["key"]
        check(
            row["row"] == i
            and [row["decision"], row["reason"]] == decisions[i]
            and k in pack.changes
            and row["kind"] in KINDS,
            "Unrecognized decision",
        )
        note = pack.notes[k]
        check(
            note.digest == row["document"] and digest(note.statement) == row["statement"],
            "Base note changed",
        )
        if row["decision"] != "keep":
            check("attachment" not in row and i not in scopes, "Excluded detail escaped")
            continue
        detail = row["attachment"]
        check(
            row["previous_read"] in (None, "yes")
            and digest(detail["detail"]) == row["proposed"]
            and all(detail[name] == v for name, v in scopes[i].items()),
            "Modified annotation",
        )
        size = pack.sources[note.source].nbytes
        window = detail["context"]
        w = detail["witness"]
        check(
            0 <= window["start"] <= note.span.start < note.span.end <= window["end"] <= size
            and window["start"] <= w["start"] < w["end"] <= window["end"]
            and w["zone"] in ZONES,
            "Bad source extent",
        )
        for part in ("context", "witness", "heading", "branch"):
            if span := detail.get(part):
                check(
                    0 <= span["start"] < span["end"] <= size
                    and len(bytes.fromhex(span["sha256"])) == 32,
                    "Bad source range",
                )
        check(("branch" in detail) == (i == 40), "Missing release context")
        accepted[k] = dict(kind=row["kind"], **detail)
    check(len(accepted) == len(scopes), "Incomplete context review")
    return accepted


def load(pack: Pack) -> dict[str, dict[str, Any]]:
    """No archive needed. The pinned file cannot be silently edited in a checkout."""
    check(fingerprint(CONTEXT) == EXPECTED, "Context supplement changed")
    return validate(pack, read(CONTEXT))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", action="store_true")
    args = cli.parse_args()
    pack = library()
    if args.archive:
        data = review(pack)
        validate(pack, data)
        save(CONTEXT, data)
        print(
            seal(
                "context-review",
                verdicts=fingerprint(DECISIONS),
                qualifications=fingerprint(SCOPES),
                library=fingerprint(CONTEXT),
            )
        )
        print("Context digest", fingerprint(CONTEXT))
    else:
        accepted = load(pack)
        print(Counter(x["kind"] for x in accepted.values()))


EXPECTED = "9a023caac550940eaae8e72efff4755d4e7cf86970d46d905490a6d2ebf5711b"


if __name__ == "__main__":
    main()
