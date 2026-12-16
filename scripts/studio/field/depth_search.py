"""Compare local search on two fixed editions and blind the selected player accounts."""

import argparse
from hashlib import sha256
from pathlib import Path

from funatlas.config import Settings
from funatlas.db import database
from funatlas.embedding import Encoder
from funatlas.encoder_assets import MODEL_REV
from funatlas.studio.design_evidence import channel_of, combine, select
from funatlas.studio.indexing import publish
from funatlas.studio.retrieval import Matches, Ranking, rank
from funatlas.studio.service import Library, pin
from funatlas.studio.updates import apply

from ..host import digest
from ..reference_check import write
from ..reference_questions import questions as controls
from . import depth_mcp
from .audit import require, tsv
from .depth_audit import audit
from .depth_questions import DEST, questions
from .replay import read

SEARCH = DEST / "search.json"
MARKS = DEST / "support.tsv"
SCORE = DEST / "support.json"


def editions():
    base, one, two, _ = audit()
    return base.pack, apply(apply(base, one), two).pack


def cases(pack):
    return [
        dict(id=r["id"], text=r["question"], key=r["key"], style=r["style"]) for r in questions()
    ] + [
        dict(
            id=r["id"],
            text=(r["history"] + " " + r["question"]).strip(),
            key=r["key"],
            style="control",
        )
        for r in controls(pack)
    ]


def results(pack, query, *, live=None, saved=None):
    hits = pack.names.match(query["text"])
    apps = hits if len(hits) == 1 else None
    reviews = query["style"] != "control"
    if live:
        conn, lib = live
        ranks = rank(
            conn,
            lib,
            query["text"],
            apps=apps,
            channels=["review"] if reviews else None,
            study=False,
        )
    else:
        ranks = Ranking(saved["lexical"], saved["vector"], Matches({}, {}, False), {})
    for keys in (ranks.lexical, ranks.vector):
        require(len(keys) == len(set(keys)) <= 40, "Unexpected search depth")
        for k in keys:
            require(
                k in pack.apps
                and (not apps or pack.apps[k] in apps)
                and (not reviews or channel_of(pack, k) == "review"),
                "Unexpected evidence scope",
            )
    return dict(
        id=query["id"],
        apps=apps,
        lexical=ranks.lexical,
        vector=ranks.vector,
        top=select(pack, combine([ranks]), [], 10),
    )


def run(old, new, inputs):
    settings = Settings()
    encoder = Encoder(settings.cache)
    with database(settings, max_size=1) as pool, pool.connection() as conn:
        parent = pin(conn, old)
        require(parent[1] == MODEL_REV, "Install the pinned vector edition first")

        def search(pack):
            edition, version = pin(conn, pack)
            require(version == MODEL_REV, "Unexpected search encoder")
            lib = Library(pack, edition, encoder, pool)
            return [results(pack, q, live=(conn, lib)) for q in inputs]

        before = search(old)
        with conn.transaction(force_rollback=True):
            added = publish(conn, new, encoder)
            require(not added["existing"], "Unexpected installed child")
            after = search(new)
        require(pin(conn, old) == parent, "Original edition changed")
        require(
            not conn.execute(
                "SELECT 1 FROM atlas_edition WHERE dataset=%s", (new.revision,)
            ).fetchone(),
            "Child remains installed",
        )
    return dict(
        base=old.revision,
        update=new.revision,
        inputs=digest(inputs),
        model=MODEL_REV,
        before=before,
        after=after,
        parent_restored=True,
    )


def panels(pack, inputs, raw):
    rows, labels = [], {}
    for q, one, two in zip(inputs, raw["before"], raw["after"], strict=True):
        if q["style"] == "control":
            continue
        keys = set(one["top"][:3]) | set(two["top"][:3])

        def order(key, q=q):
            return sha256(("player-support-v1/" + q["id"] + "/" + key).encode()).hexdigest()

        entries = []
        for i, key in enumerate(sorted(keys, key=order)):
            label = q["id"] + chr(97 + i)
            labels[label] = (q["id"], key)
            entries.append(
                dict(
                    id=label,
                    game=pack.catalog[pack.apps[key]].title,
                    statement=pack.notes[key].statement,
                )
            )
        rows.append(dict(question=q["text"], entries=entries))
    return rows, labels


def validate(old, new, inputs, raw):
    require(
        set(raw) == {"base", "update", "inputs", "model", "before", "after", "parent_restored"}
        and raw["base"] == old.revision
        and raw["update"] == new.revision
        and raw["inputs"] == digest(inputs)
        and raw["model"] == MODEL_REV
        and raw["parent_restored"] is True,
        "Unexpected search editions",
    )
    for pack, key in ((old, "before"), (new, "after")):
        for query, saved in zip(inputs, raw[key], strict=True):
            require(saved == results(pack, query, saved=saved), "Changed candidate ranking")
    return panels(new, inputs, raw)


def assess(inputs, raw, panels, labels, marks):
    ratings = {}
    for label, item in zip(labels, marks, strict=True):
        require(
            list(item) == ["id", "support", "reason"]
            and item["id"] == label
            and item["support"] in ("direct", "related", "unrelated")
            and item["reason"].isprintable()
            and 10 <= len(item["reason"]) <= 240,
            "Invalid support judgment",
        )
        ratings[labels[label]] = item["support"]
    cases = []
    for q, one, two in zip(inputs, raw["before"], raw["after"], strict=True):

        def rank_of(row, q=q):
            return row["top"].index(q["key"]) + 1 if q["key"] in row["top"] else None

        case = dict(id=q["id"], style=q["style"], before=rank_of(one), after=rank_of(two))
        if q["style"] != "control":
            require(case["before"] is None, "Supplemental key in the baseline")
            for side, row in (("old", one), ("new", two)):
                case[side] = any(ratings[(q["id"], k)] == "direct" for k in row["top"][:3])
        cases.append(case)

    def count(rows):
        control = rows[0]["style"] == "control"

        def hit(row, side):
            if control:
                return (row["after" if side == "new" else "before"] or 100) <= 5
            return row[side]

        result = dict(
            n=len(rows),
            before=sum(hit(r, "old") for r in rows),
            after=sum(hit(r, "new") for r in rows),
            gains=[r["id"] for r in rows if hit(r, "new") and not hit(r, "old")],
            losses=[r["id"] for r in rows if hit(r, "old") and not hit(r, "new")],
        )
        if not control:
            result["target"] = {
                str(k): sum((r["after"] or 100) <= k for r in rows) for k in (1, 3, 5, 10)
            }
        return result

    return dict(
        search=digest(raw),
        panels=digest(panels),
        judgments=digest(marks),
        judged=len(marks),
        all=count([r for r in cases if r["style"] != "control"]),
        **{
            g: count([r for r in cases if r["style"] == g])
            for g in ("named", "anonymous", "control")
        },
        cases=cases,
    )


def verify(editions_pair=None):
    old, new = editions_pair or editions()
    inputs = cases(old)
    raw = read(SEARCH)
    panels, labels = validate(old, new, inputs, raw)
    result = assess(inputs, raw, panels, labels, list(tsv(MARKS)))
    require(result == read(SCORE), "Changed supplemental comparison")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--database", nargs=2, type=Path, metavar=("OUT", "PANELS"))
    mode.add_argument("--write", action="store_true")
    args = parser.parse_args()
    old, new = editions()
    if args.database:
        inputs = cases(old)
        raw = run(old, new, inputs)
        panels, _ = validate(old, new, inputs, raw)
        write(args.database[0], raw)
        write(args.database[1], panels)
        return
    if args.write:
        inputs = cases(old)
        raw = read(SEARCH)
        panels, labels = validate(old, new, inputs, raw)
        write(SCORE, assess(inputs, raw, panels, labels, list(tsv(MARKS))))
    score = verify((old, new))
    print({k: v for k, v in score.items() if k != "cases"})
    print("MCP", depth_mcp.verify(new))


if __name__ == "__main__":
    main()
