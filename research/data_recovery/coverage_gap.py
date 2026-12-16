"""Explain review coverage from a frozen public capture and a named review edition."""

import argparse
import csv
import io
import json
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path

from funatlas.studio.updates import decode
from research.label_recovery.panel import check
from scripts.studio.field import pagination_frame, review_loss

from . import capture_depth, edition, public_edition
from .receipts import digest

REPORT = Path("docs/v05/data/coverage-gap.md")
SUPPLY = {
    "no_rows": "No review rows returned",
    "no_capture": "Rows returned, no text retained at input",
    "edited_only": "Only edited reviews",
    "no_passage": "Unchanged reviews, no eligible passage",
    "none_drawn": "Eligible reviews, none drawn",
    "some_drawn": "Eligible reviews, partly drawn",
    "all_drawn": "Eligible reviews, all drawn",
}


@dataclass(frozen=True)
class Game:
    """Supply and draws always refer to the parent, even when a later edition adds pages."""

    genre: str
    plan: str
    raw_rows: int
    captured: int
    unchanged: int
    usable: int
    sampled_usable: int
    study_candidates: int
    study_draws: int
    study_outcomes: dict[str, int]
    update_draws: int
    parent_notes: int
    edited_notes: int
    notes: int
    parent_reports: int
    reports: int
    added_topics: int

    @property
    def supply(self):
        if not self.raw_rows:
            return "no_rows"
        if not self.captured:
            return "no_capture"
        if not self.unchanged:
            return "edited_only"
        if not self.usable:
            return "no_passage"
        if not self.sampled_usable:
            return "none_drawn"
        return "all_drawn" if self.sampled_usable == self.usable else "some_drawn"


def study():
    """Check the two public ledgers before joining any original decisions to a new edition."""
    raw = capture_depth.BASELINE.read_bytes()
    check(digest(raw) == capture_depth.BASELINE_SHA256, "Changed study ledger")
    original = pagination_frame._games()
    rows = {}
    for row in csv.DictReader(io.StringIO(raw.decode()), delimiter="\t", strict=True):
        app = int(row["app"])
        check(app in original and app not in rows, "Unknown or repeated game")
        row.update({k: int(row[k]) for k in review_loss.COLUMNS})
        review_loss.check_game(row, original[app])
        check(
            row["received"] == row["invalid"] + row["overlap"] + row["captured"]
            and row["window"] == row["study_sampled"] + row["outside_study"]
            and row["sampled"] == row["study_sampled"] + row["first_draws"] + row["second_draws"],
            "Study draws disagree with input counts",
        )
        rows[app] = row
    check(rows.keys() == original.keys(), "Incomplete study ledger")
    return original, rows


def replay(name):
    """Use the edition replay once so that note kinds and title counts share a revision."""
    info, stages = edition.read(name)
    state, paths, counts = public_edition.load(stages)
    added = {item.note.key for p in paths for item in decode(p.read_bytes()).observations}
    captures, sources = edition.capture("extension" in info["sources"])
    rows = edition.depth(state, added, captures)
    buf = io.StringIO()
    writer = csv.DictWriter(buf, list(rows[0]), delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    pack = state.pack
    channels = Counter(pack.sources[n.source].channel for n in pack.notes.values())
    check(
        not state.high_water
        and pack.revision == info["revision"]
        and info["cutoff"] == state.original_cutoff.isoformat()
        and info["channels"] == channels
        and info["notes"] == len(pack.notes)
        and info["searchable"] == len(pack.apps)
        and channels["review"] == sum(r["reviews"] for r in rows)
        and sources == info["sources"]
        and len(added) == counts.total()
        and info["direct"] == counts[True]
        and info["unsampled"] == counts[False]
        and info["games_sha256"] == digest(buf.getvalue().encode())
        and info["total"] == edition.summary(rows),
        "Named edition disagrees with the public replay",
    )
    reports = Counter()
    edited = Counter()
    for key, note in pack.notes.items():
        source = pack.sources[note.source]
        if source.channel != "review":
            continue
        app = pack.apps[key]
        if note.kind == "report":
            reports[app, key in added] += 1
        if source.created != source.updated:
            check(key not in added, "Unexpected edited review in supplement")
            edited[app] += 1

    original, decisions = study()
    games = {}
    for row in rows:
        app = row["app"]
        c = original[app]
        old = decisions[app]
        check(
            row["genre"] == old["genre"]
            and row["plan"] == old["plan"]
            and row["previous"] - edited[app] == c["retained_unchanged_docs"]
            and 0 <= c["sampled_usable_docs"] <= c["usable_docs"] <= c["unchanged_docs"],
            "Review intersections disagree with the original capture",
        )
        games[app] = Game(
            genre=row["genre"],
            plan=row["plan"],
            raw_rows=old["received"],
            captured=c["captured_docs"],
            unchanged=c["unchanged_docs"],
            usable=c["usable_docs"],
            sampled_usable=c["sampled_usable_docs"],
            study_candidates=old["window"],
            study_draws=old["study_sampled"],
            study_outcomes={
                k.removeprefix("outcome_"): v for k, v in old.items() if k.startswith("outcome_")
            },
            update_draws=old["first_draws"] + old["second_draws"],
            parent_notes=row["previous"],
            edited_notes=edited[app],
            notes=row["reviews"],
            parent_reports=reports[app, False],
            reports=reports[app, False] + reports[app, True],
            added_topics=row["added_topics"],
        )
    check(games.keys() == original.keys(), "Incomplete coverage")
    return games


def summarize(group):
    """Except for the explicit document totals, each count gives a title one vote."""
    return dict(
        games=len(group),
        raw_rows=sum(g.raw_rows for g in group),
        captured=sum(g.captured for g in group),
        edited=sum(g.captured - g.unchanged for g in group),
        unchanged=sum(g.unchanged for g in group),
        usable=sum(g.usable for g in group),
        parent_notes=sum(g.parent_notes for g in group),
        edited_notes=sum(g.edited_notes for g in group),
        notes=sum(g.notes for g in group),
        no_raw=sum(g.raw_rows == 0 for g in group),
        no_capture=sum(g.captured == 0 for g in group),
        no_unchanged=sum(g.unchanged == 0 for g in group),
        no_usable=sum(g.usable == 0 for g in group),
        parent_unchanged_zero=sum(g.unchanged > 0 and not g.parent_notes for g in group),
        unchanged_zero=sum(g.unchanged > 0 and not g.notes for g in group),
        usable_zero=sum(g.usable > 0 and not g.notes for g in group),
        ten_usable_zero=sum(g.usable >= 10 and not g.notes for g in group),
        ten_usable_one=sum(g.usable >= 10 and g.notes == 1 for g in group),
        parent_zero=sum(g.parent_notes == 0 for g in group),
        zero=sum(g.notes == 0 for g in group),
        one=sum(g.notes == 1 for g in group),
        two_to_nine=sum(2 <= g.notes < 10 for g in group),
        ten_plus=sum(g.notes >= 10 for g in group),
        gain=sum(g.notes > g.parent_notes for g in group),
        first=sum(g.notes > 0 and not g.parent_notes for g in group),
        parent_with_report=sum(g.parent_reports > 0 for g in group),
        with_report=sum(g.reports > 0 for g in group),
        with_report_or_new_topic=sum(g.reports > 0 or g.added_topics > 0 for g in group),
        gained_report=sum(g.reports > g.parent_reports for g in group),
        new_topic=sum(g.added_topics > 0 for g in group),
        gained_report_or_topic=sum(
            g.reports > g.parent_reports or g.added_topics > 0 for g in group
        ),
        new_pairs=sum(g.added_topics for g in group),
    )


def empty_study(group):
    """Only the original study has a full set of mutually exclusive screening outcomes."""
    empty = [g for g in group if not g.notes]
    outcomes = Counter()
    for g in empty:
        outcomes.update(g.study_outcomes)
    check(
        outcomes["published"] == 0 and outcomes.total() == sum(g.study_draws for g in empty),
        "Unreconciled original outcomes for empty games",
    )
    return dict(
        no_capture=sum(not g.captured for g in empty),
        no_candidate=sum(g.captured > 0 and not g.study_candidates for g in empty),
        no_draw=sum(g.study_candidates > 0 and not g.study_draws for g in empty),
        drawn=sum(g.study_draws > 0 for g in empty),
        draws=outcomes.total(),
        outcomes=dict(outcomes),
    )


def band(n, *, capture=False):
    if n < 2:
        return str(n)
    if n < 10:
        return "2–9"
    if capture:
        return "10–99" if n < 100 else "100+"
    return "10+"


def aggregate(name, games):
    def grouped(key):
        groups = defaultdict(list)
        for g in games.values():
            groups[key(g)].append(g)
        return {label: summarize(rows) for label, rows in sorted(groups.items())}

    return dict(
        edition=name,
        total=summarize(games.values()),
        empty_study=empty_study(games.values()),
        by_supply=grouped(lambda g: g.supply),
        by_genre=grouped(lambda g: g.genre),
        by_plan=grouped(lambda g: g.plan),
        by_capture=grouped(lambda g: band(g.captured, capture=True)),
        by_parent_notes=grouped(lambda g: band(g.parent_notes)),
    )


def table(header, columns, groups):
    lines = [f"| {header} |", "| --- |" + " ---: |" * len(columns)]
    for label, row in groups:
        cells = " | ".join(f"{row[key]:,}" for key in columns)
        lines.append(f"| {label} | {cells} |")
    return "\n".join(lines)


def render(data):
    name = data["edition"]
    t = data["total"]
    study = data["empty_study"]
    outcomes = Counter(study["outcomes"])
    outside = sum(data["by_supply"][k]["zero"] for k in ("some_drawn", "none_drawn"))
    supply = table(
        "Original review supply | Games | Zero before | Zero after | First note",
        ("games", "parent_zero", "zero", "first"),
        [(label, data["by_supply"][k]) for k, label in SUPPLY.items()] + [("All games", t)],
    )
    bands = ("0", "1", "2–9", "10–99", "100+")
    groups = [(k.title(), v) for k, v in data["by_genre"].items()]
    groups += [(f"{k} captured", data["by_capture"][k]) for k in bands]
    cohorts = table(
        "Genre or capture size | Games | Zero before | Zero after | Usable but empty | One note | With report | New topic",
        ("games", "parent_zero", "zero", "usable_zero", "one", "with_report", "new_topic"),
        [*groups, ("All games", t)],
    )
    depth = table(
        "Parent notes | Games | 0 | 1 | 2–9 | 10+ | Gained notes | Gained reports | New topic",
        ("games", "zero", "one", "two_to_nine", "ten_plus", "gain", "gained_report", "new_topic"),
        [(k, data["by_parent_notes"][k]) for k in ("0", "1", "2–9", "10+")] + [("All games", t)],
    )
    verify = " --check" if name == "reach" else ""
    return f"""# Which games still lack player review notes?

Of the **{t["zero"]:,} games still without a review note**, **{t["usable_zero"]:,} had at least one eligible passage**
in the original capture. The other {t["zero"] - t["usable_zero"]:,} had none.

**Before** is the frozen v0.4 parent with both historical updates. **After** includes all
supplements in the [{name} edition](../../../eval/v05/editions/{name}.json). Review notes
rose from {t["parent_notes"]:,} to {t["notes"]:,}. They cover **{t["games"] - t["zero"]:,} of {t["games"]:,} games**, up from {t["games"] - t["parent_zero"]:,}.
Only Steam reviews count here. Each note comes from a distinct review within a game.

## What was available before the supplement?

{supply}

Steam returned {t["raw_rows"]:,} review rows through 15 December 2026 at 00:00 UTC. Input checks
and deduplication left {t["captured"]:,} reviews, including {t["edited"]:,} edited reviews. A zero applies
only to the pages and languages collected.

**{t["no_unchanged"]:,} games had no unchanged reviews**, including {t["no_capture"]:,} without captured text.
Unchanged means matching creation and update times. An eligible review also has a
passage accepted by the [index](../passage-depth.md). The last three groups compare
these reviews with the parent's three draws. The parent allowed edits and kept
{t["edited_notes"]:,} edited reviews, so even games with no eligible passage can have notes.

**{outside:,} games still without notes had eligible reviews outside the parent's draws.**
Later supplements may already have examined those reviews.

### What happened in the original study?

The [study](review-loss.md) used different passage rules. Among the {t["zero"]:,} games still
empty, {study["no_capture"]:,} lacked captured text, {study["no_candidate"]:,} had text but no candidate passage, {study["no_draw"]:,} had
candidates but no draw and **{study["drawn"]:,} had draws but no publication**.

Of the {study["draws"]:,} original draws for those {study["drawn"]:,} games, {outcomes["filtered"]:,} stopped at extraction,
{outcomes["challenged"]:,} failed the source check and {outcomes["unresolved_fields"]:,} had unresolved topics or fields.
Those decisions apply to the sampled passages. The counts cannot tell us which
other passages would support a useful observation.

## Where is evidence thin?

The first six rows group games by discovery genre. The next five regroup the same
games by original captured review count, including edits. **Usable but empty** counts
games with eligible text and zero notes after the supplements. **One note** and
**With report** also refer to the resulting edition.

{cohorts}

Games with unchanged text but no published note fell from **{t["parent_unchanged_zero"]:,} to {t["unchanged_zero"]:,}**.
Among games with ten or more eligible reviews, {t["ten_usable_zero"]:,} still have no note and
{t["ten_usable_one"]:,} have one. Of those with none, {data["by_plan"]["light"]["ten_usable_zero"]:,} were in the light plan, which
drew at most six passages per game. Different budgets and review supply limit
genre comparisons.

## Which games gained evidence?

Columns **0** through **10+** count games by their final number of review notes.
The gain columns overlap.

{depth}

Review notes include reports, reactions and attributions. Games with at least
one `report` rose from {t["parent_with_report"]:,} to {t["with_report"]:,}. Reports can describe a rule or an experience.
**{t["gained_report_or_topic"]:,} games gained a report or a new topic**, counting each game once. The
{t["new_topic"]:,} games with new topics gained {t["new_pairs"]:,} distinct game-topic pairs absent from
their parent review notes. These counts cannot establish player consensus or
verify current game rules.

## Reproduce offline

The [diagnostic](../../../research/data_recovery/coverage_gap.py) joins the public
[study counts](review-loss.tsv) and [passage counts](../passage-depth.tsv) to the
[edition replay](../../../research/data_recovery/edition.py). It keeps the original
supply fixed even for editions that add older pages. The public files support
count checks. Rechecking passage eligibility requires the private capture.

From the repository root, run the following commands with development dependencies installed.

```sh
.venv/bin/python -m research.data_recovery.coverage_gap {name}{verify}
.venv/bin/python -m research.data_recovery.coverage_gap {name} --json
.venv/bin/python -m pytest -q tests/studio/test_coverage_gap.py
```

Use the edition name alone to print tables for any [named review edition](../../../eval/v05/editions).
For a single game, add `--app` followed by its Steam app number from the
[title lookup](../../v04/reviews.csv). The output includes the supply group
and original screening outcomes without titles, identifiers or review text.
"""


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("edition", nargs="?", default="reach")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--app", type=int, help="Show one game's counts without identifiers")
    mode.add_argument("--json", action="store_true", help="Print aggregate counts as JSON")
    mode.add_argument("--check", action="store_true", help="Check the published reach report")
    args = parser.parse_args(argv)
    games = replay(args.edition)
    if args.app is not None:
        if args.app not in games:
            parser.error("Game outside the frozen catalog")
        game = games[args.app]
        print(json.dumps(dict(supply=game.supply, **asdict(game)), indent=2))
        return
    data = aggregate(args.edition, games)
    if args.json:
        print(json.dumps(data, indent=2, ensure_ascii=False))
    elif args.check:
        check(REPORT.read_bytes() == render(data).encode(), "Missing or stale coverage report")
        print(f"Verified {args.edition} coverage for {len(games):,} games.")
    else:
        print(render(data), end="")


if __name__ == "__main__":
    main()
