"""Audit the December 15 Steam capture and rank full recent pages offline."""

import argparse
import csv
import io
import json
import os
import re
from collections import Counter, defaultdict
from dataclasses import astuple, dataclass, fields, replace
from functools import cache
from hashlib import sha256
from itertools import zip_longest
from pathlib import Path

from funatlas.studio.reader import no_duplicates

from . import passage_index as index
from . import passage_report as report
from .passage_report import require

ARCHIVE = report.ROOT / ".cache/v04"
INDEX = report.ROOT / ".cache/v05/passages"
LEDGER = report.DEST / "passage-depth.tsv"
PLANS = report.EVAL / "field/sampling.jsonl"
DEST = report.DEST / "data"
SIZE = 100
FRAME_SHA256 = "38834664b5d0d1e70c909a5e9c74ef033afe0533c2ba1cae2b37d3fab7a105a4"
LANGUAGES = {language: key for key, language in index.LANGUAGES.items()}
SEALS = {
    "passage_depth_sha256": "6e9cfa0a5b388dcf0bd16110df4ec2bcc2704be3e1ed42bb50719d8de25dd5d1",
    "sampling_sha256": "cff6aed8931fff8c5c4e1df7740a20ffe8433af2ab25b4bd1b1711bbf562a17f",
    "index_manifest_sha256": "bffed4ed28be519df273127e35158a5297e1635c80b2e73c7e6867639526de5a",
}


@dataclass(frozen=True, slots=True)
class Stream:
    ordinal: int
    app: int
    language: str
    genre: str
    depth: int
    plan: str
    min_created: int
    captured_docs: int
    usable_docs: int
    supply: int
    language_docs: int
    recent_kept: int
    recent_docs: int
    oldest_ties: int
    page_sha256: str

    def recent_path(self, archive: Path = ARCHIVE) -> Path:
        return archive_path(self.app, archive) / f"{LANGUAGES[self.language]}-recent.json"


@cache
def _games() -> dict[int, dict]:
    require(index._file_hash(LEDGER) == SEALS["passage_depth_sha256"], "Depth ledger changed")
    return {r["app"]: r for r in report.read_tsv(LEDGER)}


def archive_path(app: int, archive: Path = ARCHIVE) -> Path:
    """Return the frozen app directory. Pass its parent to passage_index._reviews."""
    index._check_app(app)
    game = _games().get(app)
    require(game is not None, "App outside the frozen catalog")
    return archive / ("steam" if game["genre"] == "deckbuilder" else "casual-steam") / str(app)


def _supply(game: dict) -> int:
    # The three draws and the older retained documents are disjoint in this ledger.
    return game["usable_docs"] - game["sampled_usable_docs"] - game["legacy_usable_docs"]


def _plans(games: dict[int, dict]) -> dict[int, dict]:
    """The public sampling ledger independently records which recent pages were full."""
    require(index._file_hash(PLANS) == SEALS["sampling_sha256"], "Sampling ledger changed")
    plans = {}
    for item in report.lines(PLANS):
        if item["stage"] in ("supplement", "forum"):
            continue
        app = item["app"]
        require(app in games and app not in plans, "Unknown or repeated game")
        pages = {k: v for k, v in item["channels"].items() if k != "patch"}
        require(
            all(f"{prefix}-recent" in pages for prefix in LANGUAGES.values())
            and sum(p["distinct"] for p in pages.values()) == games[app]["captured_docs"],
            "Review channels disagree with depth ledger",
        )
        plans[app] = pages
    require(plans.keys() == games.keys(), "Missing game in sampling ledger")
    return plans


def _hint(raw: bytes, app: int, language: str, expected: dict) -> tuple[int, int, str]:
    """Use all stored rows before title-level de-duplication. Discarded times are unknown."""
    page = json.loads(raw, object_pairs_hook=no_duplicates)
    rows = page["records"]
    require(
        page["app"] == app
        and page["stream"] == f"{LANGUAGES[language]}-recent"
        and page["until"] == index.UNTIL
        and page["received"] == expected["received"] == SIZE
        and page["fetched"] == expected["fetched"]
        and page["rejected"] == expected["rejected"]
        and len(rows) + sum(page["rejected"].values()) == SIZE
        and rows,
        "Missing or mismatched full recent page",
    )
    require(
        all(
            r["channel"] == "review"
            and r["language"] == language
            and type(r["created"]) is int
            and 0 < r["created"] <= r["updated"] <= index.UNTIL
            for r in rows
        ),
        "Invalid recent review metadata",
    )
    times = [r["created"] for r in rows]
    first = min(times)
    return first, times.count(first), sha256(raw).hexdigest()


def _rank(rows: list[Stream]) -> list[Stream]:
    """Cover each game before its second language. Seed each pass with all available cohorts."""
    apps = defaultdict(list)
    for row in rows:
        apps[row.app].append(row)
    for pair in apps.values():
        pair.sort(key=lambda r: (r.language_docs, index.digest(f"{r.app}/{r.language}")))
    ordered = []
    for batch in zip_longest(*apps.values()):
        groups = defaultdict(list)
        for row in batch:
            if row:
                groups[row.genre].append(row)
        buckets = defaultdict(lambda: defaultdict(list))
        for genre in index.LABELS:
            group = sorted(
                groups[genre], key=lambda r: (r.depth, r.supply, index.digest(f"page/{r.app}"))
            )
            if group:
                ordered.append(group[0])
                for row in group[1:]:
                    buckets[row.depth][genre].append(row)
        for depth in sorted(buckets):
            for step in zip_longest(*buckets[depth].values()):
                ordered.extend(r for r in step if r)
    return [replace(r, ordinal=i) for i, r in enumerate(ordered, 1)]


def _select(games, plans, hints) -> list[Stream]:
    selected = []
    for app, game in games.items():
        pages = plans[app]
        for language, prefix in LANGUAGES.items():
            page = pages[f"{prefix}-recent"]
            if page["received"] != SIZE:
                continue
            minimum, ties, digest = hints(app, language, page)
            kept = SIZE - sum(page["rejected"].values())
            require(
                0 < minimum <= index.UNTIL
                and 1 <= ties <= kept
                and re.fullmatch("[0-9a-f]{64}", digest),
                "Invalid navigation hint",
            )
            selected.append(
                Stream(
                    ordinal=0,
                    app=app,
                    language=language,
                    genre=game["genre"],
                    depth=game["retained_docs"],
                    plan=game["plan"],
                    min_created=minimum,
                    captured_docs=game["captured_docs"],
                    usable_docs=game["usable_docs"],
                    supply=_supply(game),
                    language_docs=sum(
                        p["distinct"] for k, p in pages.items() if k.startswith(prefix + "-")
                    ),
                    recent_kept=kept,
                    recent_docs=page["distinct"],
                    oldest_ties=ties,
                    page_sha256=digest,
                )
            )
    return _rank(selected)


def build(archive: Path = ARCHIVE, root: Path = INDEX) -> list[Stream]:
    """Reconcile all capture and index counts, including games outside the selector."""
    require(
        index._file_hash(root / "manifest.json") == SEALS["index_manifest_sha256"],
        "Passage index manifest changed",
    )
    games = _games()
    report.validate(list(games.values()))
    # Replays the original identity/body rules and checks all six archive and index digests.
    require(report.collect(root, archive) == list(games.values()), "Private coverage changed")

    def hints(app, language, page):
        path = archive_path(app, archive) / f"{LANGUAGES[language]}-recent.json"
        return _hint(path.read_bytes(), app, language, page)

    return _select(games, _plans(games), hints)


def _tsv(rows: list[Stream]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter="\t", lineterminator="\n")
    writer.writerow(f.name for f in fields(Stream))
    writer.writerows(astuple(row) for row in rows)
    return buf.getvalue().encode()


def frame(folder: Path = DEST) -> list[Stream]:
    """Read the ranked public queue, checking provenance, eligibility, ordering and bytes."""
    data = (folder / "pagination-frame.tsv").read_bytes()
    summary = json.loads(
        (folder / "pagination-frame.json").read_bytes(), object_pairs_hook=no_duplicates
    )
    require(
        summary["tsv_sha256"] == sha256(data).hexdigest() == FRAME_SHA256
        and summary["inputs"] == SEALS,
        "Changed pagination frame or provenance",
    )
    reader = csv.DictReader(io.StringIO(data.decode()), delimiter="\t")
    saved = {
        (int(r["app"]), r["language"]): (
            int(r["min_created"]),
            int(r["oldest_ties"]),
            r["page_sha256"],
        )
        for r in reader
    }

    def hints(app, language, _):
        require((app, language) in saved, "Missing full recent page")
        return saved[app, language]

    games = _games()
    rows = _select(games, _plans(games), hints)
    require(data == _tsv(rows), "Unexpected stream, count or ordering")
    return rows


def _group(games: list[dict], rows: list[Stream]) -> dict:
    apps = {r["app"] for r in games}
    streams = [r for r in rows if r.app in apps]
    eligible = {r.app for r in streams}
    full = [r for r in games if r["app"] in eligible]

    def counts(group):
        return dict(
            captured_docs=sum(g["captured_docs"] for g in group),
            usable_docs=sum(g["usable_docs"] for g in group),
            supply=sum(_supply(g) for g in group),
            retained_docs=sum(g["retained_docs"] for g in group),
        )

    return dict(
        games=len(games),
        full_games=len(full),
        both_languages=len(streams) - len(full),
        full_streams=len(streams),
        english=sum(r.language == "english" for r in streams),
        schinese=sum(r.language == "schinese" for r in streams),
        one_page_row_ceiling=SIZE * len(streams),
        all_games=counts(games),
        eligible_games=counts(full),
    )


def _prefix(rows: list[Stream]) -> dict:
    games = {r.app: r.depth for r in rows}
    return dict(
        games=len(games),
        zero=sum(d == 0 for d in games.values()),
        one=sum(d == 1 for d in games.values()),
        genres=Counter(r.genre for r in rows),
        languages=Counter(r.language for r in rows),
        one_page_row_ceiling=len(rows) * SIZE,
    )


def summary(rows: list[Stream]) -> dict:
    games = list(_games().values())
    plans = _plans(_games())
    pages = [page for group in plans.values() for page in group.values()]
    recent = [p for group in plans.values() for k, p in group.items() if k.endswith("-recent")]
    titles = len({r.app for r in rows})

    def split(key, labels):
        return {label: _group([g for g in games if key(g) == label], rows) for label in labels}

    def bands(key, intervals):
        def band(g):
            return next(label for label, low in reversed(intervals.items()) if key(g) >= low)

        return split(band, intervals)

    return dict(
        format="funatlas-pagination-frame-1",
        cutoff=index.CUTOFF.isoformat(),
        inputs=SEALS,
        tsv_sha256=sha256(_tsv(rows)).hexdigest(),
        page_size=SIZE,
        capture=dict(
            review_pages=len(pages),
            received=sum(p["received"] for p in pages),
            recent_pages=len(recent),
            recent_received=sum(p["received"] for p in recent),
            recent_distinct=sum(p["distinct"] for p in recent),
            full_with_rejections=sum(r.recent_kept < SIZE for r in rows),
            full_with_oldest_ties=sum(r.oldest_ties > 1 for r in rows),
            full_kept=sum(r.recent_kept for r in rows),
            full_distinct=sum(r.recent_docs for r in rows),
            full_with_votes=sum(LANGUAGES[r.language] + "-down" in plans[r.app] for r in rows),
            vote_docs_in_full_streams=sum(r.language_docs - r.recent_docs for r in rows),
            unchanged_docs=sum(g["unchanged_docs"] for g in games),
            sampled_docs=sum(g["sampled_docs"] for g in games),
        ),
        further_rows={
            str(pages): dict(minimum=0, maximum=pages * SIZE * len(rows)) for pages in (1, 3, 5)
        },
        total=_group(games, rows),
        by_plan=split(lambda g: g["plan"], ("light", "depth", "original")),
        by_genre=split(lambda g: g["genre"], index.LABELS),
        by_parent_depth=bands(
            lambda g: g["retained_docs"], {"0": 0, "1": 1, "2": 2, "3-4": 3, "5-9": 5, "10+": 10}
        ),
        by_supply=bands(_supply, {"0": 0, "1-9": 1, "10-49": 10, "50-99": 50, "100+": 100}),
        by_capture=bands(
            lambda g: g["captured_docs"],
            {"0": 0, "1-9": 1, "10-99": 10, "100-199": 100, "200+": 200},
        ),
        prefixes={
            str(n): _prefix(rows[:n])
            for n in (
                6,
                100,
                500,
                1000,
                sum(r.depth <= 1 for r in rows[:titles]),
                titles,
                len(rows),
            )
        },
    )


def _table(label: str, groups: dict) -> str:
    lines = [
        f"| {label} | Games | Eligible | Both | English | Chinese | Streams | Captured | Supply |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for k, g in groups.items():
        counts = g["eligible_games"]
        lines.append(
            f"| {k.title().replace('-', '–')} | {g['games']:,} | {g['full_games']:,} | "
            f"{g['both_languages']:,} | {g['english']:,} | {g['schinese']:,} | "
            f"{g['full_streams']:,} | {counts['captured_docs']:,} | {counts['supply']:,} |"
        )
    return "\n".join(lines)


def markdown(s: dict) -> str:
    total, capture = s["total"], s["capture"]
    games, eligible, streams = total["games"], total["full_games"], total["full_streams"]
    all_docs, chosen = total["all_games"], total["eligible_games"]
    zero, one = s["by_parent_depth"]["0"], s["by_parent_depth"]["1"]
    weak = zero["full_games"] + one["full_games"]
    thin = sum(s["by_supply"][band]["games"] for band in ("0", "1-9"))
    thin_eligible = sum(s["by_supply"][band]["full_games"] for band in ("0", "1-9"))
    prefix = "\n".join(
        f"| {int(n):,} | {p['games']:,} | {p['zero']:,} | {p['one']:,} | "
        f"{p['languages'].get('schinese', 0):,} | {p['one_page_row_ceiling']:,} |"
        for n, p in s["prefixes"].items()
    )
    return f"""# Which games could gain from deeper Steam review pages?

The [queue](pagination-frame.tsv) covers **{streams:,} full recent pages across {eligible:,} of {games:,} games** in the 15 December 2026 capture. Of the {zero["games"]:,} games with no retained Steam review, {zero["full_games"]:,} qualify ({zero["full_games"] / zero["games"]:.1%}). Another {one["full_games"]:,} qualifying games had one. The first **{weak:,}** rows reach each of these games once across all six discovery cohorts. Here, depth counts retained Steam review documents per game in the [v0.4 parent with both historical updates](metrics.md).

**One further page per stream could return 0 to {total["one_page_row_ceiling"]:,} rows.** A stream is one game in English or Simplified Chinese. This bound assumes the same limit of {SIZE} per page and excludes all new vote filters, announcements, games and languages. The ceiling for three further pages each is {s["further_rows"]["3"]["maximum"]:,} rows. A full page can end exactly at the last review. Short responses, boundary repeats, previous vote samples, edits and duplicated bodies can all reduce yield. There is no positive lower bound on new documents or publishable observations.

## Where would another page help?

The queue reaches **{thin_eligible:,} of {thin:,} games** with fewer than ten usable reviews outside the historical draws and retained set. Across all eligible games there are already {chosen["supply"]:,} such documents. Deeper pages would mainly target games that already have substantial material. The {games - eligible:,} games outside this queue include {zero["games"] - zero["full_games"]:,} with no retained Steam review. A short page alone cannot establish that all historical reviews have been found.

**Eligible** counts games with a recent page that received 100 rows before local checks. **Both** counts eligible games where both languages filled. The language columns count full streams. **Captured** and **Supply** count documents across all review samples of eligible games, once per game and body. Supply counts usable documents outside the [frozen parent and its three draws](../passage-depth.md). It predates the [later candidate draws](coverage-extension.md) and includes material those draws may already cover.

{_table("Plan", s["by_plan"])}

{_table("Cohort", {**s["by_genre"], "all": total})}

{_table("Parent depth", s["by_parent_depth"])}

{_table("Supply per game", s["by_supply"])}

## What was captured?

The [sampling ledger](../../../eval/v04/field/sampling.jsonl) records {capture["review_pages"]:,} review pages with {capture["received"]:,} rows, including {capture["recent_pages"]:,} recent pages with {capture["recent_received"]:,} rows. The full recent pages received {streams * SIZE:,} rows. Of these, {capture["full_kept"]:,} survived input checks and {capture["full_distinct"]:,} contributed distinct documents. Full and short recent pages together supplied {capture["recent_distinct"]:,} documents. Vote-filtered pages supplied {all_docs["captured_docs"] - capture["recent_distinct"]:,} more after overlap removal.

Of the {streams:,} full streams, {capture["full_with_votes"]:,} also had vote-filtered pages in the same language. Those pages contributed **{capture["vote_docs_in_full_streams"]:,} distinct documents** beyond the recent pages. A later request for older rows might encounter those documents again. These counts do not establish which rows a future page would return.

Replaying the private capture and index reproduced every field of the [game ledger](../passage-depth.tsv) for all {games:,} games. After within-game identity and body checks, {all_docs["captured_docs"]:,} distinct documents remained. Of these, {capture["unchanged_docs"]:,} had matching creation and update times, and {all_docs["usable_docs"]:,} had a searchable passage. The historical draws sampled {capture["sampled_docs"]:,} documents. The parent retained {all_docs["retained_docs"]:,}, including older sources. These sets overlap. Counts cannot identify independent authors or predict how often a design problem occurs.

## How to use the queue

{total["both_languages"]:,} games qualified in both languages. The first pass takes one stream per eligible game, preferring the language with fewer distinct documents across the existing recent and vote samples. The second pass takes the remaining languages. Each pass starts with the weakest qualifying game in each available cohort. It then visits increasing parent depth, cycling through cohorts at each depth. Within a cohort and depth, smaller supply comes first. Fixed SHA-256 tie breaks make the ordering repeatable. The [JSON](pagination-frame.json) includes counts by capture size and the language and cohort mix of each prefix.

| First streams | Games | Zero retained | One retained | Chinese streams | Maximum rows |
| ---: | ---: | ---: | ---: | ---: | ---: |
{prefix}

The [TSV](pagination-frame.tsv) uses one-based `ordinal`, Steam `app`, `language` (`english` or `schinese`), `genre`, parent `depth` and sampling `plan`. The game-level counts `captured_docs`, `usable_docs` and `supply` repeat on bilingual titles. Supply is usable minus sampled usable minus legacy usable documents. `language_docs` counts distinct documents in that language. `recent_kept` counts stored page rows and `recent_docs` counts distinct contributions. `page_sha256` covers the complete stored page.

**Treat `min_created` as a navigation hint.** It gives the oldest stored creation time in Unix seconds before deduplication. The capture did not retain an API cursor. Rejected rows have no stored timestamps on {capture["full_with_rejections"]:,} full pages. One page has multiple records at the oldest second. `oldest_ties` counts rows at that second. Check for boundary overlap, deduplicate against every earlier page and stop on lack of progress. The field cutoff remains 15 December 2026 at 00:00 UTC. A review may have been edited, deleted or reclassified since capture.

## Reproduce offline

Run these commands from the repository root. The first checks the public ledgers, queue order, hashes and generated reports. The second replays the private archive and index and independently derives the timestamps and page hashes. Use `--write` with the private inputs to regenerate all three files.

```sh
.venv/bin/python -B -m scripts.studio.field.pagination_frame
.venv/bin/python -B -m scripts.studio.field.pagination_frame --private
.venv/bin/python -B -m pytest -q tests/studio/test_pagination_frame.py
```

The [selector](../../../scripts/studio/field/pagination_frame.py) exposes `frame()` for the verified queue, `archive_path(app)` for the December capture directory of any catalog game and `row.recent_path()` for the page behind a row. No request to Steam or a model service occurs during either check.
"""


def artifacts(rows: list[Stream]) -> dict[str, bytes]:
    s = summary(rows)
    require(s["tsv_sha256"] == FRAME_SHA256, "Frozen stream queue changed")
    return {
        "pagination-frame.tsv": _tsv(rows),
        "pagination-frame.json": (json.dumps(s, indent=2, sort_keys=True) + "\n").encode(),
        "pagination-frame.md": markdown(s).encode(),
    }


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--private", action="store_true", help="Replay the frozen capture and index")
    cli.add_argument("--write", action="store_true", help="Regenerate reports from private inputs")
    args = cli.parse_args(argv)
    rows = build() if args.private or args.write else frame()
    for name, data in artifacts(rows).items():
        path = DEST / name
        if args.write:
            path.write_bytes(data)
        elif not path.is_file() or path.read_bytes() != data:
            cli.error(f"Missing or stale {name}")
    print(f"{len(rows):,} full streams across {len({r.app for r in rows}):,} games.")


if __name__ == "__main__":
    os.umask(0o077)
    main()
