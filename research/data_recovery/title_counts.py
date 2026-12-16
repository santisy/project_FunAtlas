"""Join each released title to its eligible archive and review audit counts."""

import csv
import io
from bisect import bisect_right
from collections import Counter, defaultdict
from hashlib import sha256
from html import escape
from pathlib import Path

from research.label_recovery.panel import check

from . import edition

ROOT = Path("docs/v05")
GAMES = ROOT / "games.csv"
CHART = ROOT / "review-depth.svg"
BANDS = ("No texts", "1–9", "10–49", "50–99", "100–499", "500+")
COLUMNS = ("None", "One", "2–9", "10+")


def table(rows, *, delimiter=","):
    output = io.StringIO()
    writer = csv.DictWriter(output, list(rows[0]), delimiter=delimiter, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue()


def games(bundle, record, stages):
    """Validate the public, per-title review depth against the actual wheel projection."""
    pack = bundle.pack
    captures, hashes = edition.capture("earlier" in stages)
    check(hashes == record["sources"], "Unexpected title inputs")
    added = set()
    counts = defaultdict(Counter)
    for key, note in pack.notes.items():
        channel = pack.sources[note.source].channel
        by_game = counts[pack.apps[key]]
        by_game[channel] += 1
        grade = bundle.grades.get(key)
        if channel == "review" and grade in ("paired", "cohort"):
            by_game[grade] += 1
            added.add(key)
    depth = edition.depth(bundle, added, captures)
    check(
        sha256(table(depth, delimiter="\t").encode()).hexdigest() == record["games_sha256"]
        and edition.summary(depth) == record["total"],
        "Per-game review counts differ from the release",
    )
    rows = []
    for game in sorted(depth, key=lambda item: item["app"]):
        app = game["app"]
        title = pack.catalog[app].title
        n = counts[app]
        check(
            title.strip()
            and not title.lstrip().startswith(("=", "+", "-", "@"))
            and not any(c in title for c in "\r\n\t")
            and n["review"] == game["reviews"]
            and n["paired"] + n["cohort"] == game["added"],
            "Unsafe title or unexpected note counts",
        )
        rows.append(
            dict(
                app=app,
                title=title,
                genre=game["genre"],
                review_texts=game["captured"],
                previous_notes=game["previous"],
                added_paired=n["paired"],
                added_cohort=n["cohort"],
                review_notes=game["reviews"],
                review_topics=game["topics"],
                new_topics=game["added_topics"],
                announcements=n["announcement"],
                discussions=n["discussion"],
                wiki_rules=n["wiki"],
            )
        )
    check(
        sum(
            r["review_notes"] + r["announcements"] + r["discussions"] + r["wiki_rules"]
            for r in rows
        )
        == len(pack.notes),
        "Source totals disagree",
    )
    return rows


def matrix(rows):
    """Count titles in each cell. Every title contributes exactly once, including zeros."""
    cells = [[0] * len(COLUMNS) for _ in BANDS]
    for row in rows:
        texts, notes = row["review_texts"], row["review_notes"]
        check(0 <= notes <= texts, "Expected one note per retained document")
        cells[bisect_right((1, 10, 50, 100, 500), texts)][bisect_right((1, 2, 10), notes)] += 1
    return cells


def caption(rows):
    many = [r for r in rows if r["review_texts"] >= 100]
    few = [r for r in many if r["review_notes"] <= 1]
    none = sum(r["review_notes"] == 0 for r in few)
    return (
        f"{len(many):,} titles had at least 100 review texts in the capture for this edition. "
        f"Of these, {len(few):,} have at most one indexed review note, including {none:,} with none."
    )


def svg(rows):
    cells = matrix(rows)
    out = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="960" height="566" viewBox="0 0 960 566" role="img" aria-labelledby="title desc">',
        '<title id="title">How many reviews make it into the index?</title>',
        f'<desc id="desc">{escape(caption(rows))} Each cell counts games, with shading by row percentage. The linked CSV contains all games.</desc>',
        '<rect width="960" height="566" rx="18" fill="#f7f7ff"/>',
        '<g font-family="Arial, Helvetica, sans-serif">',
    ]

    def label(x, y, text, size=18, color="#191740", weight=400, align="start"):
        out.append(
            f'<text x="{x}" y="{y}" text-anchor="{align}" font-size="{size}" fill="{color}" font-weight="{weight}">{escape(text)}</text>'
        )

    label(32, 44, "How many reviews make it into the index?", 28, weight=700)
    label(925, 42, f"{len(rows):,} games", 19, "#4c4e70", 700, "end")
    label(
        32, 81, "Each cell counts games. Darker cells mark a larger share of games in that row.", 19
    )
    label(32, 145, "Texts per game", weight=700)
    label(527, 118, "Indexed Steam review notes per game", 17, "#4c4e70", 600, "middle")
    for i, name in enumerate(COLUMNS):
        label(296 + 154 * i, 145, name, weight=700, align="middle")
    label(925, 145, "Games", weight=700, align="end")
    totals = Counter()
    for i, row in enumerate(cells):
        y = 193 + i * 53
        games_in_row = sum(row)
        label(32, y, BANDS[i], 20, weight=600)
        label(925, y, f"{games_in_row:,}", 20, align="end")
        for j, value in enumerate(row):
            share = value / games_in_row if games_in_row else 0
            shade = bisect_right((0.05, 0.25, 0.50, 0.75), share)
            color = ("#ebedfa", "#e4e6ff", "#aaa8f6", "#5044cc", "#191740")[shade]
            x = 296 + 154 * j
            out.append(
                f'<rect x="{x - 74}" y="{y - 31}" width="148" height="47" rx="7" fill="{color}"/>'
            )
            label(x, y, f"{value:,}", 21, "#ffffff" if shade >= 3 else "#191740", 700, "middle")
            totals[j] += value
    label(32, 508, "All games", 20, weight=700)
    for j, value in sorted(totals.items()):
        label(296 + 154 * j, 508, f"{value:,}", 21, weight=700, align="middle")
    label(925, 508, f"{len(rows):,}", 20, weight=700, align="end")
    label(
        32,
        546,
        "Texts count distinct review bodies within a game. Only the capture used by this edition is included.",
        17,
        "#4c4e70",
    )
    return "\n".join([*out, "</g>", "</svg>", ""])
