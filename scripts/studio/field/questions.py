"""Select independent synthetic retrieval targets without loading the retrieval implementation."""

import argparse
import csv
from collections import Counter
from hashlib import sha256
from pathlib import Path

from funatlas.studio.fieldwork import Observation
from funatlas.studio.pack import rows

ROOT = Path(__file__).resolve().parents[3]
AUDITS = ROOT / "eval/v04"
DATA = ROOT / "src/funatlas/data/field"
ORDER = "funatlas-v04-fresh-questions-2/"
GROUPS = ("deckbuilder", "puzzle", "management", "idle", "arcade", "tabletop")
PILOT_WIKI = {2868840, 2379780, 646570, 2784470, 3784030, 3265700, 2400510, 2427700}
SCOPES = (
    "brief",
    "direct",
    "brief",
    "direct",
    "brief",
    "direct",
    "direct",
    "implicit",
    "brief",
    "direct",
    "implicit",
    "brief",
)


def exclusions(audits: Path) -> set[str]:
    keys = set()
    for name in (
        "field/steam-spot.tsv",
        "field/confirmation.tsv",
        "field/validation.tsv",
        "field/admission-validation.tsv",
        "field/casual-validation.tsv",
        "field/precision-calibration.tsv",
        "field/precision-test.tsv",
        "wiki/validation.tsv",
        "dialogue/holdout.tsv",
    ):
        with (audits / name).open() as table:
            keys.update(r["key"] for r in csv.DictReader(table, delimiter="\t") if r["key"])
    for name, columns in (
        ("chronology-pilot", ("change", "review")),
        ("chronology-review", ("change", "review")),
        ("view-review", ("positive", "negative")),
    ):
        with (audits / f"field/{name}.tsv").open() as table:
            keys.update(row[k] for row in csv.DictReader(table, delimiter="\t") for k in columns)
    return keys


def channel(row):
    if row.sample == "wiki":
        return "wiki"
    if row.sample == "discussion":
        return "forum"
    if row.sample == "patch":
        return "update"
    return row.sample[:2]


def select(pool: list[Observation], genres: dict[int, str], banned: set[str]):
    """Choose one distinct application per item. Scarcer sources are visited first."""
    by_group = {g: [] for g in GROUPS}
    for row in pool:
        if row.note.key not in banned and not (row.source.wiki and row.app in PILOT_WIKI):
            by_group[genres[row.app]].append(row)
    used = set()
    for group in GROUPS:
        entries = sorted(
            by_group[group], key=lambda r: sha256((ORDER + r.note.key).encode()).digest()
        )
        roles = ["wiki", "wiki", "update", "update"]
        roles += (
            ["forum", "forum"] + ["en", "zh"] * 3 if group == "deckbuilder" else ["en", "zh"] * 4
        )
        for i, role in enumerate(roles):
            eligible = [r for r in entries if r.app not in used]
            if not eligible:
                raise ValueError(f"Insufficient distinct games in {group}")
            picked = next((r for r in eligible if channel(r) == role), eligible[0])
            used.add(picked.app)
            yield group, SCOPES[i], role, picked


def main():
    from funatlas.studio.cohorts import CatalogRow
    from funatlas.studio.depth import current_pack

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--field", type=Path, default=DATA)
    p.add_argument("--audits", type=Path, default=AUDITS)
    p.add_argument("--questions", type=Path, help="Validate the order after writing questions")
    args = p.parse_args()
    base = current_pack()
    groups = dict.fromkeys(base.catalog, "deckbuilder")
    names = {app: row.title for app, row in base.catalog.items()}
    for entry in rows(args.field / "catalog.jsonl", CatalogRow):
        groups[entry.row.app] = entry.genre
        names[entry.row.app] = entry.row.title
    pool = [
        r
        for path in ["observations.jsonl", "rules.jsonl"]
        for r in rows(args.field / path, Observation)
    ]
    chosen = list(select(pool, groups, exclusions(args.audits)))
    targets = []
    for i, (genre, style, requested, row) in enumerate(chosen, 1):
        targets.append((f"q{i:02d}", row.note.key))
        if not args.questions:
            print(
                *targets[-1],
                genre,
                style,
                requested,
                channel(row),
                names[row.app],
                row.note.statement,
                sep="\t",
            )
    if args.questions:
        with args.questions.open() as fp:
            questions = list(csv.DictReader(fp, delimiter="\t"))
        valid = [(r["id"], r["key"]) for r in questions] == targets
        for q, (_, style, _, item) in zip(questions, chosen, strict=True):
            text = q["question"] + " " + q["history"]
            if (
                (style == "brief") != bool(q["history"])
                or not q["question"]
                or q["key"] in text
                or item.note.statement in text
            ):
                valid = False
        if not valid:
            raise ValueError("Independently selected targets or context assignments changed")
        print("Verified", len(questions), "cases", dict(Counter(channel(r[-1]) for r in chosen)))


if __name__ == "__main__":
    main()
