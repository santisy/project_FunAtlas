"""Project the public review and news ledgers into the optional offline package."""

import argparse
import csv
import gzip
import os
from collections import Counter
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from funatlas.studio import snapshot
from funatlas.studio.fieldwork import Observation, expanded_pack
from research.label_recovery.panel import check

from . import edition, news_edition, supplement

NEWS = ("pilot", "confirmation", "recheck")


def with_announcements(state, name, load):
    """The recovery study appends to the frozen confirmation replay."""
    check(name in NEWS, "Unknown news edition")
    if name != "recheck":
        return load(state, name)
    from . import news_recheck

    check(news_recheck.MANIFEST_SHA is not None, "Unpinned recovery study")
    return news_recheck.replay(load(state, "confirmation"))


def review_grades(stages):
    grades = {}
    for name in stages:
        path = supplement.DEST / name / "reviews.tsv"
        with path.open(encoding="utf-8", newline="") as stream:
            for row in csv.DictReader(stream, delimiter="\t", strict=True):
                key = row["key"]
                check(key not in grades, "Repeated supplement observation")
                grades[key] = "cohort" if row["mask"] == "unsampled" else "paired"
    return grades


def projection(base, pack, grades, *, reviews, news):
    """Serialize only additions. Replaying the result must reproduce every Pack field."""
    check(
        base.plan.cutoff == pack.plan.cutoff and base.notes.keys() <= pack.notes.keys(),
        "Snapshot moved the cutoff or removed notes",
    )
    parts = []
    counts = Counter()
    for key, note in pack.notes.items():
        if key in base.notes:
            continue
        screen = pack.screening.get(key)
        source = pack.sources[note.source]
        grade = "paired" if source.channel == "announcement" else grades.get(key, "earlier")
        obs = Observation(
            app=pack.apps[key],
            source=source,
            note=note,
            transition=pack.changes.get(key),
            sample=screen.sample if screen else "patch",
        )
        parts.append(
            snapshot.encode(snapshot.Entry(observation=obs, grade=grade, screening=screen))
        )
        counts[grade] += 1
    payload = b"".join(parts)
    doc = snapshot.Manifest(
        format="funatlas-snapshot-1",
        reviews=reviews,
        news=news,
        base=base.revision,
        revision=pack.revision,
        nbytes=len(payload),
        sha256=sha256(payload).hexdigest(),
        additions=len(parts),
        grades=dict(counts),
        searchable=len(pack.apps),
        new_games=[a for a in pack.games if a not in base.games],
    )
    return doc, payload


def verify(folder, base, pack, grades, doc):
    check(
        {p.name for p in folder.iterdir()} == {"manifest.json", "observations.jsonl.gz"},
        "Unexpected file in the public snapshot directory",
    )
    restored = snapshot.load(folder, base=base)
    check(
        restored.manifest == doc
        and restored.pack == pack
        and restored.pack.stats() == pack.stats()
        and restored.pack.coverage_by_genre == pack.coverage_by_genre
        and all(restored.grades[key] == grade for key, grade in grades.items())
        and sum(grade != "earlier" for grade in restored.grades.values())
        == len(grades) + len(pack.changes) - len(base.changes),
        "Snapshot and public replay disagree",
    )


def prepare(reviews, news, folder, *, write=False):
    record, stages = edition.read(reviews)
    state = edition.load(reviews)
    grades = review_grades(stages)
    check(
        Counter(grades.values()) == Counter(paired=record["direct"], cohort=record["unsampled"]),
        "Review grade counts differ",
    )
    state = with_announcements(state, news, news_edition.load)
    check(not state.high_water, "Historical release moved a cutoff")
    base, pack = expanded_pack(), state.pack
    doc, payload = projection(base, pack, grades, reviews=reviews, news=news)
    check(folder.absolute() == folder.resolve(), "Unexpected snapshot path")
    pin = sha256(snapshot.encode(doc)).hexdigest()
    if folder.resolve() == snapshot.BUNDLE.resolve():
        check(pin == snapshot.MANIFEST_SHA256, "Stage and review this snapshot before packaging")
    if write:
        folder.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=folder.parent) as work:
            stage = Path(work)
            (stage / "manifest.json").write_bytes(snapshot.encode(doc))
            (stage / "observations.jsonl.gz").write_bytes(gzip.compress(payload, mtime=0))
            verify(stage, base, pack, grades, doc)
            for name in ("observations.jsonl.gz", "manifest.json"):
                os.replace(stage / name, folder / name)
    verify(folder, base, pack, grades, doc)
    return doc.model_dump(exclude={"new_games"})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("reviews")
    cli.add_argument("news", choices=NEWS)
    cli.add_argument("--folder", type=Path, default=snapshot.BUNDLE)
    cli.add_argument(
        "--write", action="store_true", help="Replace the selected package after verification"
    )
    args = cli.parse_args()
    print(prepare(args.reviews, args.news, args.folder, write=args.write))
