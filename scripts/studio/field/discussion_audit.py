"""Seal and reconcile the complete additional discussion cohort before it can be published."""

import argparse
import json
import os
from collections import Counter
from pathlib import Path

from funatlas.studio.fieldwork import Observation, expanded_pack
from funatlas.studio.pack import rows

from ..casual_catalog_api import encode
from ..isolation import ROOT
from .admit_build import recover
from .audit import PUBLIC, require, tsv
from .precision_sample import file_hash
from .replay import read

PLAN = "300a877d9fc5920d575525e8ba5b8c49a7dcd92a50e6db2b88e2d3c694e6f0fa"
FIELDS = (
    "support",
    "scope",
    "subject",
    "nuance",
    "useful",
    "mechanic",
    "condition",
    "response",
    "stance",
    "kind",
    "topic",
    "version",
    "privacy",
)
COLUMNS = ("key", *FIELDS, "decision", "reason")


def subset(folder: Path):
    pack = expanded_pack(folder)
    selected = [
        o
        for o in rows(folder / "observations.jsonl", Observation)
        if o.sample == "discussion" and pack.genres[o.app] != "deckbuilder"
    ]
    return pack, sorted(selected, key=lambda o: o.note.key)


def describe(row: Observation, genre: str) -> dict:
    info = row.source.discussion
    x = row.note.experience
    require(info and x and genre != "deckbuilder", "Expected a structured new discussion")
    missing = [field for field in ("condition", "response") if not getattr(x, field)]
    if x.stance == "unassessed":
        missing.append("stance")
    return dict(
        app=row.app,
        genre=genre,
        key=row.note.key,
        build=info.build,
        source=row.source.sha256,
        span=row.note.span.sha256,
        absent=missing,
    )


def canonical(selected) -> bytes:
    return b"".join(encode(o.model_dump(mode="json", exclude_none=True)) + b"\n" for o in selected)


def seal(folder: Path, forum: Path, out: Path):
    require(
        file_hash(ROOT / "docs/v04/discussion-plan.md") == PLAN, "Discussion review plan changed"
    )
    pack, selected = subset(folder)
    out.mkdir(mode=0o700)
    sources = out / "sources.jsonl"
    proposed = out / "observations.jsonl"
    proposed.write_bytes(canonical(selected))
    inputs = recover(selected, out, None, forum, pack.genres, pack.catalog)
    with sources.open("xb") as f:
        for row, candidate in zip(selected, inputs, strict=True):
            info = row.source.discussion
            require(info and row.note.key == candidate.fragment.key, "Discussion source mismatch")
            f.write(
                encode(
                    dict(
                        key=row.note.key,
                        app=row.app,
                        title=pack.catalog[row.app].title,
                        group=pack.genres[row.app],
                        build=info.build,
                        timestamp=row.source.created,
                        text=candidate.fragment.text,
                    )
                )
                + b"\n"
            )
    plan = dict(
        plan=PLAN,
        sources=file_hash(sources),
        observations=file_hash(proposed),
        items=[describe(r, pack.genres[r.app]) for r in selected],
    )
    (out / "discussion-sample.json").write_text(json.dumps(plan, indent=2) + "\n")
    (out / "header.tsv").write_text("\t".join(COLUMNS) + "\n")
    print(len(selected), plan["sources"], plan["observations"])


def assess(item: dict, row: dict) -> str:
    require(tuple(row) == COLUMNS and row["key"] == item["key"], "Misaligned discussion assessment")
    require(
        len(row["reason"].strip()) >= 12
        and row["reason"].isprintable()
        and row["reason"][0] not in "=+-@",
        "Invalid discussion rationale",
    )
    require(set(item["absent"]) <= {"condition", "response", "stance"}, "Invalid absence")
    for name in FIELDS:
        expected = ("na",) if name in item["absent"] else ("ok", "fail")
        require(row[name] in expected, f"Inapplicable discussion field {name}")
    decision = "hold" if any(row[k] == "fail" for k in FIELDS) else "pass"
    require(row["decision"] == decision, "Inconsistent discussion decision")
    return decision


def review(root=PUBLIC, *, candidate=None):
    plan = read(root / "discussion-sample.json")
    require(
        plan["plan"] == file_hash(ROOT / "docs/v04/discussion-plan.md") == PLAN,
        "Changed discussion registration",
    )
    if candidate:
        from hashlib import sha256

        pack, selected = subset(candidate)
        require(
            sha256(canonical(selected)).hexdigest() == plan["observations"]
            and plan["items"] == [describe(r, pack.genres[r.app]) for r in selected],
            "Discussion candidates changed after assessment",
        )
    judgments = {}
    items = plan["items"]
    require(
        [o["key"] for o in items] == sorted({o["key"] for o in items}),
        "Repeated or unordered discussion candidate",
    )
    sheet = tsv(root / "discussion-review.tsv")
    for item, row in zip(items, sheet, strict=True):
        judgments[item["key"]] = assess(item, row)
    return judgments, items


def counts(grades: dict, items: list) -> dict:
    def totals(group):
        return dict(Counter(grades[i["key"]] for i in group))

    return {
        "reviewed": len(items),
        "titles": len({i["app"] for i in items}),
        "decisions": totals(items),
        **{
            name: {
                label: totals([i for i in items if i[name] == label])
                for label in sorted({i[name] for i in items})
            }
            for name in ("genre", "build")
        },
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--candidate", type=Path)
    cli.add_argument("--prepare", type=Path, help="Fresh private review directory")
    cli.add_argument("--forum", type=Path)
    a = cli.parse_args()
    os.umask(0o077)
    if a.prepare:
        if not a.candidate or not a.forum:
            cli.error("Preparing requires --candidate and --forum")
        seal(a.candidate, a.forum, a.prepare)
    else:
        print(json.dumps(counts(*review(candidate=a.candidate)), indent=2))


if __name__ == "__main__":
    main()
