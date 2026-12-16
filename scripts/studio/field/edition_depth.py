"""Measure Steam review coverage after replaying explicit historical supplements offline."""

import argparse
import csv
import io
import json
import os
from collections import Counter, defaultdict
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from statistics import median, quantiles

from funatlas.studio.records import Note
from funatlas.studio.sources import Source
from funatlas.studio.updates import State, apply, decode
from research.evidence_loop.editions import HERE, parent

from . import passage_report as passage

COVERAGE = passage.DEST / "passage-depth.tsv"
STAGES = ("parent", "added", "edition")
CAPTURE = ("captured_docs", "unchanged_docs", "usable_docs", "sampled_docs")
BANDS = (("0", 0), ("1", 1), ("2", 2), ("3-4", 3), ("5-9", 5), ("10+", 10))


@dataclass(frozen=True)
class Review:
    app: int
    note: Note
    source: Source


def _counts(items: list[Review]) -> dict:
    """A document is a full review body within a game. Details belong to individual notes."""
    documents = {}
    kinds, stances = Counter(), Counter()
    topics = set()
    paired = plain_reports = 0
    for r in items:
        doc = r.app, r.source.sha256
        metadata = r.source.language, r.source.created == r.source.updated
        if documents.setdefault(doc, metadata) != metadata:
            raise ValueError("Inconsistent metadata for the same review body in a game")
        topics.update(r.note.topics)
        kinds[r.note.kind] += 1
        x = r.note.experience
        stances[x.stance if x else None] += 1
        if x and x.condition is not None and x.response is not None:
            paired += 1
        if r.note.kind == "report" and x and x.condition is None and x.response is None:
            plain_reports += 1

    unchanged = sum(same for _, same in documents.values())
    return dict(
        docs=len(documents),
        topics=len(topics),
        unchanged_docs=unchanged,
        edited_docs=len(documents) - unchanged,
        english_docs=sum(lang == "english" for lang, _ in documents.values()),
        schinese_docs=sum(lang == "schinese" for lang, _ in documents.values()),
        notes=len(items),
        condition_and_response_notes=paired,
        unassessed_notes=stances["unassessed"],
        no_experience_notes=stances[None],
        report_notes=kinds["report"],
        plain_report_notes=plain_reports,
        reaction_notes=kinds["reaction"],
        attribution_notes=kinds["attribution"],
    )


def _game(capture, groups):
    app = capture["app"]
    row = {k: capture[k] for k in ("app", "genre", "plan", *CAPTURE)}
    counts = {stage: _counts(groups[stage].get(app, [])) for stage in STAGES}
    for name in counts["parent"]:
        for stage in STAGES:
            row[f"{stage}_{name}"] = counts[stage][name]
        if name == "topics":
            row["new_topics"] = row["edition_topics"] - row["parent_topics"]
    if (
        row["parent_docs"] != capture["retained_docs"]
        or row["parent_unchanged_docs"] != capture["retained_unchanged_docs"]
    ):
        raise ValueError(f"Parent disagrees with the public ledger for AppID {app}")
    if (
        row["edition_docs"] != row["parent_docs"] + row["added_docs"]
        or row["edition_edited_docs"] != row["parent_edited_docs"]
        or row["edition_unchanged_docs"] > row["unchanged_docs"]
        or row["edition_docs"] > row["captured_docs"]
    ):
        raise ValueError(f"Reviews exceed the historical capture or overlap for AppID {app}")
    return row


def _depth(rows, stage):
    values = [r[f"{stage}_docs"] for r in rows]
    percentiles = quantiles(values, n=100, method="inclusive")
    return dict(
        p25=percentiles[24],
        median=median(values),
        p75=percentiles[74],
        p90=percentiles[89],
        p95=percentiles[94],
        maximum=max(values),
        games_with_reviews=sum(n > 0 for n in values),
        games_with_condition_and_response=sum(
            r[f"{stage}_condition_and_response_notes"] > 0 for r in rows
        ),
        games_zero=values.count(0),
        games_one=values.count(1),
        games_two=values.count(2),
        games_three_to_four=sum(3 <= n <= 4 for n in values),
        games_five_plus=sum(n >= 5 for n in values),
        games_ten_plus=sum(n >= 10 for n in values),
        games_ten_plus_three_topics=sum(
            r[f"{stage}_docs"] >= 10 and r[f"{stage}_topics"] >= 3 for r in rows
        ),
    )


def _by_topic(items, topics):
    tagged = {name: [] for name in topics}
    for r in items:
        for name in r.note.topics:
            tagged[name].append(r)
    result = {}
    for name, group in tagged.items():
        counts = _counts(group)
        result[name] = dict(
            games=len({r.app for r in group}),
            docs=counts["docs"],
            notes=counts["notes"],
            condition_and_response_notes=counts["condition_and_response_notes"],
        )
    return result


def _gains(rows):
    """Partition on original depth, including games with no new admissions."""
    groups = defaultdict(list)
    for row in rows:
        band = next(name for name, low in reversed(BANDS) if row["parent_docs"] >= low)
        groups[band].append(row)
    return {
        name: dict(
            games=len(group),
            games_gaining_docs=sum(r["added_docs"] > 0 for r in group),
            added_docs=sum(r["added_docs"] for r in group),
            median_added_docs=median(r["added_docs"] for r in group),
            games_reaching_ten_plus_three_topics=sum(
                (r["parent_docs"] < 10 or r["parent_topics"] < 3)
                and r["edition_docs"] >= 10
                and r["edition_topics"] >= 3
                for r in group
            ),
            games_gaining_topics=sum(r["new_topics"] > 0 for r in group),
            new_game_topic_pairs=sum(r["new_topics"] for r in group),
            games_gaining_first_condition_and_response=sum(
                r["parent_condition_and_response_notes"] == 0
                and r["added_condition_and_response_notes"] > 0
                for r in group
            ),
        )
        for name, group in groups.items()
    }


def _summary(rows, groups, topics=None):
    result = dict(
        games=len(rows),
        capture={name: sum(r[name] for r in rows) for name in CAPTURE},
        gain_by_starting_depth=_gains(rows),
    )
    for stage in STAGES:
        items = [r for row in rows for r in groups[stage].get(row["app"], ())]
        result[stage] = dict(
            **_counts(items),
            distinct_body_hashes=len({r.source.sha256 for r in items}),
            depth=_depth(rows, stage),
        )
        if topics is not None:
            result[stage]["by_topic"] = _by_topic(items, topics)
    return result


def build(state: State, updates: list[Path]) -> tuple[dict, bytes]:
    """Replay in memory from the checked v0.4 parent. No archive or serving state changes."""
    original = state.pack
    if (
        state.high_water
        or original.revision != json.loads((HERE / "registration.json").read_bytes())["edition"]
    ):
        raise ValueError("Expected the frozen v0.4 parent with both historical updates")
    chain = []
    for path in updates:
        delta = decode(path.read_bytes())
        if not delta.historical:
            raise ValueError("Expected a historical Steam review supplement")
        state = apply(state, delta)
        chain.append(
            dict(
                revision=state.pack.revision,
                games=len(delta.windows),
                notes=len(delta.observations),
            )
        )

    captures = passage.read_tsv(COVERAGE)
    passage.validate(captures)
    cohorts = {r["app"]: r["genre"] for r in captures}
    if cohorts != original.genres or original.catalog.keys() != cohorts.keys():
        raise ValueError("Coverage and catalog cohorts differ")
    groups = {stage: defaultdict(list) for stage in STAGES}
    pack = state.pack
    for key, note in pack.notes.items():
        source = pack.sources[note.source]
        if source.channel == "review":
            item = Review(pack.apps[key], note, source)
            groups["edition"][item.app].append(item)
            groups["parent" if key in original.notes else "added"][item.app].append(item)
    rows = [_game(c, groups) for c in captures]
    out = io.StringIO()
    writer = csv.DictWriter(out, list(rows[0]), delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    data = out.getvalue().encode()

    report = dict(
        format="funatlas-edition-depth-1",
        cutoff=state.original_cutoff.isoformat(),
        parent_revision=original.revision,
        revision=pack.revision,
        parent_searchable_records=len(original.apps),
        searchable_records=len(pack.apps),
        updates=chain,
        passage_depth_sha256=sha256(COVERAGE.read_bytes()).hexdigest(),
        by_game_sha256=sha256(data).hexdigest(),
        **_summary(rows, groups, pack.topics),
        by_genre={
            genre: _summary([r for r in rows if r["genre"] == genre], groups)
            for genre in sorted(set(pack.genres.values()))
        },
    )
    admitted = sum(link["notes"] for link in chain)
    if not (
        admitted
        == report["added"]["notes"]
        == report["added"]["docs"]
        == len(pack.apps) - len(original.apps)
    ):
        raise ValueError("Unreconciled review admissions")
    return report, data


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "updates", nargs="+", type=Path, help="Canonical updates in parent-first order"
    )
    cli.add_argument("--out", type=Path, required=True, help="Report directory")
    cli.add_argument(
        "--write", action="store_true", help="Regenerate both files instead of checking"
    )
    args = cli.parse_args(argv)
    report, tsv = build(parent(), args.updates)
    summary = (json.dumps(report, indent=2, sort_keys=True) + "\n").encode()
    if args.write:
        args.out.mkdir(parents=True, exist_ok=True)
    for name, data in (("depth.json", summary), ("by-game.tsv", tsv)):
        path = args.out / name
        if args.write:
            path.write_bytes(data)
        elif not path.is_file() or path.read_bytes() != data:
            cli.error(f"Missing or stale {name}")
    print(
        f"{report['games']:,} games, {report['edition']['docs']:,} Steam review documents, "
        f"{report['added']['docs']:,} added."
    )


if __name__ == "__main__":
    os.umask(0o077)
    main()
