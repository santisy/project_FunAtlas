"""Compare private document coverage with the original and two historical v0.4 draws."""

import argparse
import csv
import io
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

from . import passage_index as index
from . import review_counts

ROOT = Path(__file__).resolve().parents[3]
EVAL = ROOT / "eval/v04"
DATA = ROOT / "src/funatlas/data"
DEST = ROOT / "docs/v05"
ROUNDS = ("backfill", "depth-round")
FIELDS = (
    "app",
    "genre",
    "plan",
    "captured_docs",
    "unchanged_docs",
    "usable_docs",
    "searchable_windows",
    "sampled_passages",
    "sampled_docs",
    "sampled_unchanged_docs",
    "sampled_usable_docs",
    "legacy_docs",
    "legacy_captured_docs",
    "legacy_sampled_docs",
    "legacy_usable_docs",
    "base_docs",
    "first_added_docs",
    "second_added_docs",
    "retained_docs",
    "retained_unchanged_docs",
    "retained_usable_docs",
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def lines(path):
    with path.open("rb") as f:
        yield from map(json.loads, f)


def legacy():
    """An old named source can reappear in a sample under a non-digest identifier."""
    names = {
        game["key"]: game["app_id"]
        for name in ("studio/plan.json", "depth/manifest.json")
        for game in json.loads((DATA / name).read_bytes())["games"]
    }
    aliases = {}
    carried = defaultdict(set)
    for family in ("studio", "depth"):
        for batch in lines(DATA / family / "batches.jsonl"):
            for source in batch["sources"]:
                if source["channel"] == "review":
                    ref = names[source["game"]], source["sha256"]
                    require(aliases.setdefault(source["key"], ref) == ref, "Ambiguous legacy key")
        for note in lines(DATA / family / "notes.jsonl"):
            if note["source"] in aliases:
                app, sha = aliases[note["source"]]
                require(sha == note["digest"], "Legacy note digest changed")
                carried[app].add(sha)
    return {app: key for key, app in names.items()}, aliases, carried


def history():
    """Only the original release and the two published historical supplements enter here."""
    sampled = defaultdict(list)
    accepted = [defaultdict(set) for _ in range(3)]
    published = set()
    for item in review_counts.table(EVAL / "field/decisions.tsv"):
        if item["sample"].startswith(("en-", "zh-")):
            app = int(item["app"])
            sampled[app].append(item["key"])
            if item["outcome"] == "published":
                published.add((app, item["key"]))
    for i, name in enumerate(("field", *ROUNDS)):
        if i:
            batches = json.loads((EVAL / name / "selection.json").read_bytes())["packets"]
            for app, keys in batches.items():
                sampled[int(app)].extend(keys)
            rows = json.loads((EVAL / name / "update.json").read_bytes())["observations"]
        else:
            rows = lines(DATA / "field/observations.jsonl")
        for entry in rows:
            source, note, app = entry["source"], entry["note"], entry["app"]
            if source["channel"] != "review":
                continue
            if i:
                require(note["key"] in batches[str(app)], "Addition outside historical sample")
            else:
                published.remove((app, note["key"]))
            require(source["sha256"] == note["digest"], "Retained source mismatch")
            accepted[i][app].add(source["sha256"])
    require(not published, "Missing published review")
    return sampled, accepted


def resolve(app, name, keys, captured, aliases):
    lookup = {f"{name}-r{sha[:14]}": sha for sha in captured}
    require(len(lookup) == len(captured), "Ambiguous digest prefix")
    sampled = set()
    for key in keys:
        source = key.rsplit("-", 1)[0]
        if source in aliases:
            game, sha = aliases[source]
            require(game == app and sha in captured, "Legacy source absent from capture")
        else:
            require(source in lookup, "Sampled review absent from capture")
            sha = lookup[source]
        sampled.add(sha)
    return sampled


def collect(root, archive):
    manifest = index._manifest(root)
    require(manifest["by_game_sha256"] == index._file_hash(index.BY_GAME), "Cohort table changed")
    names, aliases, earlier = legacy()
    samples, rounds = history()
    games = {g["app"]: g for g in review_counts.counts(EVAL)}
    result = []
    for genre, stats in manifest["genres"].items():
        pages, totals = [], Counter()
        capture = archive / ("steam" if genre == "deckbuilder" else "casual-steam")
        with index._open(root, genre) as db:
            usable = defaultdict(set)
            for app, language, sha in db.execute("SELECT app, language, sha FROM documents"):
                usable[app].add(sha.hex())
                totals[language, "documents"] += 1
            sizes = dict(db.execute("SELECT app, stop-first FROM games ORDER BY app"))
            for language in index.LANGUAGES.values():
                totals[language, "passages"] = db.execute(
                    f"SELECT count(*) FROM {language}"
                ).fetchone()[0]
        require(len(sizes) == stats["games"], "Game count mismatch")
        for app, count in sizes.items():
            game = games.pop(app)
            require(game["genre"] == genre, "Wrong genre")
            captured, unchanged = set(), set()
            for row, _ in index._reviews(capture, app, pages):
                captured.add(row["sha256"])
                totals[row["language"], "reviews"] += 1
                if row["created"] == row["updated"]:
                    unchanged.add(row["sha256"])
                    totals[row["language"], "unchanged"] += 1
            eligible = usable[app]
            sampled = resolve(app, names.get(app, f"g{app}"), samples[app], captured, aliases)
            old = earlier[app]
            study, first, second = [r[app] for r in rounds]
            base = old | study
            retained = base | first | second
            require(eligible <= unchanged, "Ineligible document in index")
            require((study | first | second) <= sampled, "New review outside sample")
            require(len(captured) == game["review_inputs"], "Capture count mismatch")
            require(len(old) == game["earlier_notes"], "Earlier documents differ")
            require(len(retained) == game["steam_notes"], "Retained document count mismatch")
            result.append(
                dict(
                    app=app,
                    genre=genre,
                    plan=game["sample"],
                    captured_docs=len(captured),
                    unchanged_docs=len(unchanged),
                    usable_docs=len(eligible),
                    searchable_windows=count,
                    sampled_passages=len(samples[app]),
                    sampled_docs=len(sampled),
                    sampled_unchanged_docs=len(sampled & unchanged),
                    sampled_usable_docs=len(sampled & eligible),
                    legacy_docs=len(old),
                    legacy_captured_docs=len(old & captured),
                    legacy_sampled_docs=len(old & sampled),
                    legacy_usable_docs=len(old & eligible),
                    base_docs=len(base),
                    first_added_docs=len(first),
                    second_added_docs=len(second),
                    retained_docs=len(retained),
                    retained_unchanged_docs=len(retained & unchanged),
                    retained_usable_docs=len(retained & eligible),
                )
            )
        require(
            len(pages) == stats["pages"]
            and index.digest("".join(pages)) == stats["capture_sha256"],
            "Capture input hashes changed",
        )
        for language in index.LANGUAGES.values():
            for measure, expected in stats[language].items():
                require(totals[language, measure] == expected, "Manifest counts changed")
        require(
            sum(sizes.values())
            == sum(stats[lang]["passages"] for lang in index.LANGUAGES.values()),
            "Window totals differ",
        )
    require(not games, "Missing games")
    return sorted(result, key=lambda r: r["app"])


def tsv(rows):
    out = io.StringIO()
    writer = csv.DictWriter(out, FIELDS, delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def read_tsv(path):
    rows = []
    for row in review_counts.table(path):
        require(tuple(row) == FIELDS, "Unexpected coverage columns")
        rows.append({k: v if k in ("genre", "plan") else int(v) for k, v in row.items()})
    return rows


def validate(rows):
    """The public release can check the ledger side and all set relationships offline."""
    official = {g["app"]: g for g in review_counts.counts(EVAL)}
    additions = [
        {
            r["app"]: r["reviews"]
            for r in json.loads((EVAL / name / "summary.json").read_bytes())["cases"]
        }
        for name in ROUNDS
    ]
    require([r["app"] for r in rows] == sorted(official), "Incomplete or unordered coverage")
    for row in rows:
        app = row["app"]
        expected = official[app]
        require(
            row["genre"] == expected["genre"]
            and row["plan"] == expected["sample"]
            and row["captured_docs"] == expected["review_inputs"]
            and row["sampled_passages"] == expected["sampled_passages"]
            and row["legacy_docs"] == expected["earlier_notes"]
            and row["retained_docs"] == expected["steam_notes"]
            and row["first_added_docs"] == additions[0].get(app, 0)
            and row["second_added_docs"] == additions[1].get(app, 0),
            "Historical counts changed",
        )
        require(
            all(row[k] >= 0 for k in FIELDS[3:])
            and row["usable_docs"] <= row["unchanged_docs"] <= row["captured_docs"]
            and row["usable_docs"] <= row["searchable_windows"]
            and bool(row["usable_docs"]) == bool(row["searchable_windows"])
            and row["sampled_docs"] <= min(row["sampled_passages"], row["captured_docs"])
            and row["legacy_docs"] <= row["base_docs"]
            and row["legacy_sampled_docs"] == 0
            and row["legacy_captured_docs"] == row["legacy_docs"]
            and row["legacy_usable_docs"] <= row["legacy_captured_docs"]
            and row["legacy_usable_docs"] <= row["retained_usable_docs"]
            and row["retained_usable_docs"] - row["legacy_usable_docs"]
            <= row["sampled_usable_docs"]
            and row["base_docs"] + row["first_added_docs"] + row["second_added_docs"]
            == row["retained_docs"]
            and row["retained_docs"] - row["legacy_docs"] <= row["sampled_docs"],
            "Invalid per-game coverage",
        )
        for group in ("sampled", "retained"):
            require(
                row[f"{group}_usable_docs"]
                <= row[f"{group}_unchanged_docs"]
                <= row[f"{group}_docs"]
                and row[f"{group}_usable_docs"] <= row["usable_docs"]
                and row[f"{group}_unchanged_docs"] <= row["unchanged_docs"],
                "Invalid document intersection",
            )


def cohorts(rows):
    for genre in index.LABELS:
        yield genre.title(), [r for r in rows if r["genre"] == genre]
    yield "All games", rows


def total(rows, key):
    return sum(r[key] for r in rows)


def depth(rows, key):
    values = [r[key] for r in rows]
    return dict(
        median=median(values),
        zero=values.count(0),
        one=values.count(1),
        few=sum(2 <= n < 10 for n in values),
        middle=sum(10 <= n < 100 for n in values),
        tail=sum(n >= 100 for n in values),
        ten=sum(n >= 10 for n in values),
        maximum=max(values),
    )


def figure(rows):
    """Compare overlapping sets of games on identical 0-100% scales."""
    bars, descriptions = [], []
    for i, (name, group) in enumerate(cohorts(rows)):
        n = len(group)
        usable = depth(group, "usable_docs")["ten"]
        retained = depth(group, "retained_docs")["ten"]
        descriptions.append(
            f"{name}, {n:,} games. {usable:,} with at least ten searchable reviews "
            f"and {retained:,} with at least ten retained reviews."
        )
        y = 141 + i * 41
        if name == "All games":
            bars.append(f'<rect y="{y - 24}" width="936" height="48" fill="#e4f1ec"/>')
        bars.append(f'<text x="25" y="{y + 6}" font-weight="700">{name}</text>')
        bars.append(f'<text x="218" y="{y + 6}" text-anchor="end">{n:,}</text>')
        for x, value, color in ((251, usable, "#087568"), (598, retained, "#a74a21")):
            bars.append(f'<rect x="{x}" y="{y - 7}" width="171" height="14" fill="#dce4e4"/>')
            bars.append(
                f'<rect x="{x}" y="{y - 7}" width="{171 * value / n:.3f}" height="14" fill="{color}"/>'
            )
            bars.append(
                f'<text x="{x + 235}" y="{y + 6}" text-anchor="end" font-weight="700">{value:,}</text>'
            )
            bars.append(
                f'<text x="{x + 311}" y="{y + 6}" text-anchor="end" fill="#34505a">{value / n:.1%}</text>'
            )
    title = "Games with at least 10 distinct Steam reviews"
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="936" height="456" viewBox="0 0 936 456" role="img" aria-labelledby="title" aria-describedby="desc">
<title id="title">{title}</title>
<desc id="desc">Bars show the percentage of each cohort. {" ".join(descriptions)}</desc>
<rect width="936" height="456" fill="#fbfcfa"/>
<rect width="936" height="80" fill="#12393b"/>
<g font-family="Arial, Helvetica, sans-serif" font-size="18" fill="#17383c">
<text x="25" y="35" fill="white" font-size="26" font-weight="700">{title}</text>
<text x="25" y="62" fill="#cfe9df" font-size="17">Each bar shows the share of games in its row, on a scale from 0 to 100%.</text>
<g font-weight="700" font-size="17">
<text x="25" y="108">Cohort</text>
<text x="218" y="108" text-anchor="end">Games</text>
<text x="251" y="108" fill="#056357">Searchable in private archive</text>
<text x="598" y="108" fill="#903f1b">Retained in v0.4</text>
</g>
<path d="M25 119H909" stroke="#bfcfcb"/>
{chr(10).join(bars)}
<text x="25" y="440" font-size="16" fill="#34505a">Search covers unedited reviews with an eligible passage. Retained counts include both historical updates.</text>
</g>
</svg>
"""


def number(value):
    return f"{value:,.1f}".removesuffix(".0")


def table(headers, rows):
    def line(parts):
        return "| " + " | ".join(parts) + " |"

    result = [line(headers), line(["---"] + ["---:"] * (len(headers) - 1))]
    for label, *values in rows:
        require(len(values) + 1 == len(headers), "Table width changed")
        result.append(line([label, *map(number, values)]))
    return "\n".join(result)


def markdown(rows):
    sums = {k: total(rows, k) for k in FIELDS[3:]}
    counts = []
    distribution = []
    by_game = []
    for name, group in cohorts(rows):
        counts.append(
            (
                name,
                len(group),
                total(group, "captured_docs"),
                total(group, "unchanged_docs"),
                total(group, "usable_docs"),
                total(group, "searchable_windows"),
                total(group, "sampled_docs"),
                total(group, "retained_docs"),
            )
        )
        usable = depth(group, "usable_docs")
        sampled = depth(group, "sampled_docs")
        kept = depth(group, "retained_docs")
        by_game.append(
            (
                name,
                usable["median"],
                usable["zero"],
                usable["ten"],
                sampled["median"],
                kept["median"],
                kept["zero"],
                kept["ten"],
            )
        )
    for label, key in (
        ("Captured", "captured_docs"),
        ("Unchanged", "unchanged_docs"),
        ("Usable", "usable_docs"),
        ("Sampled in v0.4", "sampled_docs"),
        ("Retained in v0.4", "retained_docs"),
    ):
        d = depth(rows, key)
        distribution.append(
            (label, *(d[k] for k in ("median", "zero", "one", "few", "middle", "tail", "maximum")))
        )
    available = [r for r in rows if r["usable_docs"] and not r["retained_docs"]]
    opposite = sum(not r["usable_docs"] and r["retained_docs"] > 0 for r in rows)
    light = [r for r in rows if r["plan"] == "light"]
    missed = sums["usable_docs"] - sums["sampled_usable_docs"]
    groups = table(
        ["Cohort", "Games", "Captured", "Unchanged", "Usable", "Windows", "Sampled", "Retained"],
        counts,
    )
    tails = table(
        ["Review set", "Median", "0", "1", "2–9", "10–99", "100+", "Maximum"], distribution
    )
    medians = table(
        [
            "Cohort",
            "Usable median",
            "0 usable",
            "10+ usable",
            "Sampled median",
            "Retained median",
            "0 retained",
            "10+ retained",
        ],
        by_game,
    )
    return f"""# Steam review coverage by game

**{len(available):,} games have searchable review text in the private archive and no retained Steam review in v0.4.** Of those, {depth(available, "usable_docs")["ten"]:,} have at least ten searchable reviews. Another {opposite:,} games have a retained review and no eligible passage in the private index.

![Games with ten or more distinct review texts by cohort. Across all games, {usable["ten"]:,} reach this depth in private search and {kept["ten"]:,} in v0.4.](passage-depth.svg)

The chart counts games with ten or more review documents, regardless of topic. The [v0.4 release metric](../v04/release.md) additionally requires three topics. A review may contribute several overlapping passages. It counts once per game, regardless of how many times it matches a search.

## What entered each collection?

The [Steam capture](../v04/collection.md) covers English and Simplified Chinese reviews through 15 December 2026 at 00:00 UTC. Each discovery cohort uses a different set of games. All columns after **Games** count distinct review documents except **Windows**, which counts passages.

{groups}

* **Captured** counts reviews after input checks and removal of repeated identities or identical bodies within a game. Several reviews may come from the same person.
* **Unchanged** requires matching creation and update times. **Usable** also requires at least one contiguous passage accepted by the [private index](passage-index.md). **Windows** includes every accepted one- or two-sentence passage. The median game has {number(depth(rows, "searchable_windows")["median"])} such windows.
* **Sampled** counts reviews that supplied an extraction candidate to the original v0.4 study or the two historical draws. The {sums["sampled_passages"]:,} sampled passages came from {sums["sampled_docs"]:,} distinct documents. We checked that count using full document hashes within each game.
* **Retained** counts documents behind Steam review notes in the base edition and both historical updates. It excludes discussions, announcements and later exploratory work.

## Where do the sets overlap?

The two processes used different eligibility rules. The v0.4 sampler could select edited reviews and limited the number of passages per game. The private search index requires unchanged reviews and admits all eligible windows.

| Historical set | All documents | Edited | Unchanged | Also usable in private search |
| --- | ---: | ---: | ---: | ---: |
| Sampled | {sums["sampled_docs"]:,} | {sums["sampled_docs"] - sums["sampled_unchanged_docs"]:,} | {sums["sampled_unchanged_docs"]:,} | {sums["sampled_usable_docs"]:,} |
| Retained | {sums["retained_docs"]:,} | {sums["retained_docs"] - sums["retained_unchanged_docs"]:,} | {sums["retained_unchanged_docs"]:,} | {sums["retained_usable_docs"]:,} |

The base edition retained {sums["base_docs"]:,} documents, including {sums["legacy_docs"]:,} carried over from an earlier edition. The [first update](../v04/backfill.md) added {sums["first_added_docs"]:,} documents and the [second](../v04/depth-round.md) added {sums["second_added_docs"]:,}. The capture contains all {sums["legacy_captured_docs"]:,} earlier documents. None entered a v0.4 draw, and {sums["legacy_usable_docs"]:,} are usable in private search.

**{missed:,} usable documents fell outside all three draws.** This count includes the {sums["legacy_usable_docs"]:,} usable earlier documents. The other {missed - sums["legacy_usable_docs"]:,} were neither sampled nor retained. These counts cannot tell a designer how many of the reviews address a particular question.

## How uneven is coverage?

Medians and maxima count documents per game. The columns from **0** through **100+** count games in disjoint ranges, including games with no reviews in that set.

{tails}

The next table breaks out the medians and the numbers of games with zero or at least ten documents. These medians include every game in the cohort.

{medians}

Sampling budgets explain part of the gap. Of the {len(light):,} games in the lighter plan, {depth(light, "usable_docs")["ten"]:,} have at least ten usable documents. That plan allowed up to six sampled review passages per game. The depth sample and original deckbuilding cohort had larger allowances. These differences limit comparisons across genres.

## Check the numbers

The [per-game TSV](passage-depth.tsv) has one row per Steam app. Join `app` to the [title lookup](../v04/reviews.csv). Fields ending in `_docs` count distinct review bodies within an app. Intersections such as `sampled_usable_docs` require the same full SHA-256 body digest in both sets. `base_docs` includes `legacy_docs`. Both `added_docs` columns are increments.

From the repository root, the first command checks the TSV against the [public ledgers](../v04/collection.md#how-many-passages-survived-review) and regenerates the Markdown and SVG in memory. The second command also checks per-game coverage and intersections against the private capture and index. Add `--write` to the second command to replace the three generated files.

```sh
.venv/bin/python -m scripts.studio.field.passage_report
.venv/bin/python -m scripts.studio.field.passage_report --archive .cache/v04 --index .cache/v05/passages
```

The [report code](../../scripts/studio/field/passage_report.py) reconciles earlier source aliases against the earlier editions and rejects ambiguous hash prefixes. Only the private check can reproduce which individual documents are searchable.
"""


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, help="Private parent of the two Steam captures")
    cli.add_argument("--index", type=Path, help="Private passage index directory")
    cli.add_argument("--write", action="store_true", help="Regenerate all three outputs")
    args = cli.parse_args()
    if bool(args.archive) != bool(args.index) or (args.write and not args.index):
        cli.error("Provide both --archive and --index for private checks and regeneration")
    rows = collect(args.index, args.archive) if args.index else read_tsv(DEST / "passage-depth.tsv")
    validate(rows)
    for ext, encode in [("tsv", tsv), ("md", markdown), ("svg", figure)]:
        path = DEST / f"passage-depth.{ext}"
        data = encode(rows).encode()
        if args.write:
            path.write_bytes(data)
        else:
            require(path.read_bytes() == data, f"Stale {path.name}")
    print(f"Verified {len(rows):,} games and three coverage files.")


if __name__ == "__main__":
    main()
