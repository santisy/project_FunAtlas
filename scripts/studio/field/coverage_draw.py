"""Draw new private Steam review leads offline. Print only counts and the output hash."""

import argparse
import hashlib
import json
import math
import os
import re
import tempfile
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from itertools import groupby
from pathlib import Path

from funatlas.studio.catalog import listings
from funatlas.studio.cohorts import CatalogRow
from funatlas.studio.reader import no_duplicates
from funatlas.studio.sources import Span

from . import passage_index as index
from . import passage_report as report
from .coverage_draw_rank import Choice, Signal, diverse, shingles, signal
from .passage_report import require
from .selection import clean_key, source_for, windows

CACHE = report.ROOT / ".cache"
ARCHIVE = CACHE / "v04"
PRIVATE = CACHE / "v05"
OUTPUT = CACHE / "v05-data/raw/coverage.jsonl"
FOLLOWUP = report.ROOT / "research/maker_questions/followup"
TRIALS = report.ROOT / "research/evidence_loop"
# Hash the complete ordered lead files, including candidates dropped before extraction.
PANELS = {
    "dev": (20, 720, "4293f0eeefd52ea860c2b1f51c27c8efb30d4689ca6f84e4a4204edb3873364a"),
    "prospective": (30, 1077, "9d6d25aaabe376fed74e045b41c8c2c84bede8fd5963352a6a2de11a724f32a7"),
}


@dataclass(frozen=True)
class Game:
    genre: str
    title: str
    retained: int
    # The public per-game ledger predates the exploratory supplements.
    extra: int = 0


@dataclass
class History:
    names: dict[int, str] = field(default_factory=dict)
    aliases: dict[str, tuple[int, str]] = field(default_factory=dict)
    samples: dict[int, list[str]] = field(default_factory=dict)
    followup: dict[int, list[str]] = field(default_factory=dict)
    approved: dict[int, set[str]] = field(default_factory=dict)
    panels: dict[int, set[str]] = field(default_factory=dict)
    bodies: set[str] = field(default_factory=set)
    spans: set[str] = field(default_factory=set)

    def block_keys(self):
        """Block even cross-game copies. Resolve historical aliases against full hashes below."""
        for _, sha in self.aliases.values():
            self.bodies.add(sha[:14])
        for sources in (self.approved, self.panels):
            for hashes in sources.values():
                self.bodies.update(sha[:14] for sha in hashes)
        for draws in (self.samples, self.followup):
            for app, keys in draws.items():
                for key in keys:
                    source, span = key.rsplit("-", 1)
                    require(re.fullmatch("[0-9a-f]{10}", span), "Invalid historical span")
                    if source in self.aliases:
                        require(self.aliases[source][0] == app, "Wrong legacy game")
                    else:
                        suffix = source.rsplit("-", 1)[-1]
                        require(re.fullmatch("r[0-9a-f]{14}", suffix), "Unknown review source")
                        self.bodies.add(suffix[1:])
                    self.spans.add(span)

    def check(self, app, captured):
        """Reconcile even edited and rejected historical reviews against this game's capture."""
        for draws in (self.samples, self.followup):
            keys = draws.get(app, [])
            if not keys:
                continue
            found = report.resolve(
                app, self.names.get(app, f"g{app}"), keys, captured, self.aliases
            )
            require(len(found) == len(keys), "Duplicate sample within a game")
            require(all(sha[:14] in self.bodies for sha in found), "Incomplete sample mask")
        for pool in (self.approved, self.panels):
            require(pool.get(app, set()) <= captured.keys(), "Missing approved or panel source")


def _panels(private: Path) -> tuple[dict[int, set[str]], set[str]]:
    sources, spans = defaultdict(set), set()
    for name, (files, expected, seal) in PANELS.items():
        base = private / name / "accounts"
        paths = sorted(base.glob("*/leads.json"))
        require(len(paths) == files, "Missing candidate pools")
        digest = hashlib.sha256()
        count = 0
        for path in paths:
            raw = path.read_bytes()
            digest.update(raw)
            for hit in json.loads(raw, object_pairs_hook=no_duplicates)["pool"]:
                count += 1
                sources[hit["app"]].add(hit["sha256"])
                spans.add(hit["span"][:10])
        require(count == expected and digest.hexdigest() == seal, "Candidate pools changed")
    return dict(sources), spans


def frame(private: Path) -> tuple[dict[int, Game], History]:
    """Load only frozen catalog and exposure metadata. No scores or evaluation labels enter."""
    depth = report.read_tsv(report.DEST / "passage-depth.tsv")
    report.validate(depth)
    names, aliases, legacy = report.legacy()
    samples, rounds = report.history()
    require(sum(map(len, samples.values())) == 113151, "Historical sample changed")
    packets = json.loads((FOLLOWUP / "selection.json").read_bytes())["packets"]
    followup = {int(k): v for k, v in packets.items()}
    require(sum(map(len, followup.values())) == 10, "Maker follow-up changed")
    panels, spans = _panels(private)
    for family in ("studio", "depth"):
        for note in report.lines(report.DATA / family / "notes.jsonl"):
            spans.add(note["span"]["sha256"][:10])
    extra = defaultdict(set)
    for folder, count in (
        (FOLLOWUP, 4),
        (TRIALS / "development", 31),
        (TRIALS / "prospective", 51),
    ):
        additions = json.loads((folder / "update.json").read_bytes())["observations"]
        require(len(additions) == count, "Supplement counts changed")
        for item in additions:
            source, note = item["source"], item["note"]
            require(
                source["channel"] == "review" and source["sha256"] == note["digest"],
                "Unbound supplementary review",
            )
            extra[item["app"]].add(source["sha256"])
            spans.add(note["span"]["sha256"][:10])
    catalog = {
        g.app: ("deckbuilder", g.title) for g in listings().values() if g.status == "released"
    }
    with (report.DATA / "field/catalog.jsonl").open("rb") as rows:
        for raw in rows:
            entry = CatalogRow.model_validate_json(raw)
            require(entry.row.app not in catalog, "Duplicate release")
            catalog[entry.row.app] = entry.genre, entry.row.title
    games, approved = {}, {}
    for row in depth:
        app = row["app"]
        genre, title = catalog.pop(app)
        retained = legacy[app].union(*(r.get(app, set()) for r in rounds))
        require(
            genre == row["genre"] and len(retained) == row["retained_docs"],
            "Catalog or retained count changed",
        )
        games[app] = Game(genre, title, len(retained), len(extra[app] - retained))
        approved[app] = retained | extra[app]
    require(
        not catalog
        and (samples.keys() | panels.keys() | followup.keys() | extra.keys()) <= games.keys(),
        "Review outside released catalog",
    )
    prior = History(names, aliases, samples, followup, approved, panels, spans=spans)
    return games, prior


def _sample(row: dict) -> str:
    require(type(row.get("recommended")) is bool, "Missing recommendation")
    language = {"english": "en", "schinese": "zh"}[row["language"]]
    return language + ("-up" if row["recommended"] else "-down")


def _replay(choice: Choice, row: dict, fetched: str):
    """Batch equivalent of passage_index.verify, reusing the already validated game pages."""
    h = choice.hit
    source = source_for(f"g{h.app}", row, fetched)
    body = row["text"].encode()
    span = Span(start=h.start, end=h.end, sha256=h.span)
    require(
        row["channel"] == "review"
        and row["updated"] == row["created"]
        and h.language == row["language"]
        and h == index._hit(h.app, row["language"], h.text, row["sha256"], h.start)
        and choice.sample == _sample(row)
        and span.check(body)
        and body[h.start : h.end] == h.text.encode(),
        "Selected source or UTF-8 window changed",
    )
    offset = len(body[: h.start].decode())
    eligible = windows(row["text"], patch=False, chinese=h.language == "schinese")
    require((offset, h.text) in eligible, "Passage no longer eligible")
    return source, span


def _candidates(db, bounds, app, captured, prior, selected, stats):
    first, stop = bounds
    rows = db.execute(
        "SELECT p.doc, d.app, d.language, d.sha, p.start, p.text FROM passages p "
        "JOIN documents d ON p.doc=d.rowid WHERE p.rowid>=? AND p.rowid<? ORDER BY p.rowid",
        (first, stop),
    )
    seen = set()
    out = []
    for _, items in groupby(rows, key=lambda r: r[0]):
        group = list(items)
        _, game, language, raw, *_ = group[0]
        sha = raw.hex()
        require(game == app and sha not in seen and sha in captured, "Wrong index document")
        seen.add(sha)
        row, _ = captured[sha]
        require(
            row["language"] == language and row["updated"] == row["created"],
            "Ineligible index document",
        )
        stats["indexed"] += 1
        stats["windows"] += len(group)
        if sha[:14] in prior.bodies or sha in selected:
            stats["blocked"] += 1
            if sha[:14] not in prior.bodies:
                stats["copies_of_selected"] += 1
            continue
        stats["fresh"] += 1
        best = None
        chinese = language == "schinese"
        for _, _, _, _, start, text in group:
            evidence = signal(text, chinese)
            if evidence is None or (best and evidence.score <= best[0].score):
                continue
            hit = index._hit(app, language, text, sha, start)
            if hit.span[:10] not in prior.spans and hit.span not in selected:
                best = evidence, hit
        if best:
            evidence, hit = best
            out.append(Choice(hit, _sample(row), evidence, shingles(hit.text, chinese)))
    return out


@dataclass(slots=True)
class Ranked:
    order: int
    depth: int
    signal: Signal
    row: dict = field(repr=False)


def _rank(game, choices, captured, selected):
    # A one-rank step is comparable to doubling existing depth or a large quality difference.
    # The capped availability adjustment favours games with fewer chances to supply a lead.
    depth = min(20, game.retained + game.extra)
    offset = round(16 * math.log2(1 + depth)) + 2 * min(6, len(choices).bit_length() - 1)
    previous = -1000
    for rank, choice in enumerate(diverse(choices), 1):
        h = choice.hit
        source, span = _replay(choice, *captured[h.sha256])
        require(h.span not in selected and h.sha256 not in selected, "Repeated source or passage")
        selected.update((h.span, h.sha256))
        previous = max(previous + 1, offset + 15 * (rank - 1) - choice.signal.score)
        row = dict(
            key=h.key,
            genre=game.genre,
            app=h.app,
            title=game.title,
            source=source.model_dump(mode="json"),
            span=span.model_dump(mode="json"),
            sample=choice.sample,
            passage=h.text,
            rank=rank,
            priority=0,
            score=choice.signal.score,
        )
        yield Ranked(previous, game.retained, choice.signal, row)


def draw(
    root: Path, archive: Path, games: dict[int, Game], prior: History, by_game: Path = index.BY_GAME
) -> tuple[list[Ranked], Counter]:
    prior.block_keys()
    manifest = index._manifest(root)
    require(manifest["by_game_sha256"] == index._file_hash(by_game), "Cohort table changed")
    stats = Counter()
    selected, ranked = set(), []
    all_games = set(games)
    for genre, apps in index._catalog(by_game).items():
        capture = archive / ("steam" if genre == "deckbuilder" else "casual-steam")
        pages = []
        expected = manifest["genres"][genre]
        with index._open(root, genre) as db:
            bounds = {app: (start, stop) for app, start, stop in db.execute("SELECT * FROM games")}
            require(bounds.keys() == apps.keys(), "Game frame changed")
            before = stats.copy()
            for app, (count, total) in sorted(apps.items()):
                start = len(pages)
                captured = {
                    r["sha256"]: (r, fetched) for r, fetched in index._reviews(capture, app, pages)
                }
                require(
                    len(captured) == total and len(pages) == start + count, "Capture count changed"
                )
                require(app in all_games and games[app].genre == genre, "Missing released game")
                all_games.remove(app)
                prior.check(app, captured)
                fresh = stats["fresh"]
                choices = _candidates(db, bounds[app], app, captured, prior, selected, stats)
                if stats["fresh"] > fresh:
                    stats["fresh_games"] += 1
                    if not games[app].retained:
                        stats["fresh_zero_games"] += 1
                stats["candidates"] += len(choices)
                ranked.extend(_rank(games[app], choices, captured, selected))
        require(index.digest("".join(pages)) == expected["capture_sha256"], "Archive hash changed")
        for key, metric in (("windows", "passages"), ("indexed", "documents")):
            require(
                stats[key] - before[key]
                == sum(expected[lang][metric] for lang in index.LANGUAGES.values()),
                "Index totals changed",
            )
    require(not all_games, "Incomplete index")
    ranked.sort(key=lambda item: (item.order, item.row["source"]["sha256"], item.row["app"]))
    require(len({r.row["key"] for r in ranked}) == len(ranked), "Ambiguous passage key")
    for i, item in enumerate(ranked, 1):
        item.row["priority"] = i
    return ranked, stats


def summary(rows):
    apps = Counter(r.row["app"] for r in rows)
    cells = defaultdict(set)
    bands = Counter()
    for r in rows:
        cells[r.row["app"]].add(r.row["sample"])
        bands[
            "0" if not r.depth else "1" if r.depth == 1 else "2-9" if r.depth < 10 else "10+"
        ] += 1
    return {
        "games": len(apps),
        "max_per_game": max(apps.values(), default=0),
        "formerly_zero": len({r.row["app"] for r in rows if r.depth == 0}),
        "formerly_one": len({r.row["app"] for r in rows if r.depth == 1}),
        "depth": bands,
        "genres": Counter(r.row["genre"] for r in rows),
        "sample": Counter(r.row["sample"] for r in rows),
        "both_languages": sum(len({s[:2] for s in v}) == 2 for v in cells.values()),
        "both_votes": sum(len({s[3:] for s in v}) == 2 for v in cells.values()),
        "response": sum(r.signal.response for r in rows),
        "linked": sum(r.signal.linked for r in rows),
        "personal": sum(r.signal.personal for r in rows),
    }


def _encoded(rows: list[Ranked]):
    for item in rows:
        yield (json.dumps(item.row, ensure_ascii=False, separators=(",", ":")) + "\n").encode()


def write(rows: list[Ranked], path: Path, *, verify: bool = False) -> str:
    """Create a private file atomically. For an existing draw, only read and compare bytes."""
    require(not path.is_symlink(), "Refusing symlink")
    if verify and not path.exists():
        raise ValueError("No frozen selection to verify")
    if not verify:
        path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    require(
        not path.parent.is_symlink() and not path.parent.stat().st_mode & 0o077,
        "Output directory must be private",
    )
    digest = hashlib.sha256()
    if verify or path.exists():
        require(path.is_file() and not path.stat().st_mode & 0o077, "Insecure private draw")
        with path.open("rb") as source:
            for line in _encoded(rows):
                require(source.readline() == line, "Selection changed")
                digest.update(line)
            require(not source.read(1), "Selection changed")
    else:
        with tempfile.NamedTemporaryFile(dir=path.parent) as temp:
            for line in _encoded(rows):
                temp.write(line)
                digest.update(line)
            temp.flush()
            require(index._file_hash(Path(temp.name)) == digest.hexdigest(), "Incomplete draw")
            os.link(temp.name, path)
    return digest.hexdigest()


def main():
    os.umask(0o077)
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify", action="store_true", help="Repeat the draw and compare all bytes")
    args = cli.parse_args()
    games, prior = frame(PRIVATE)
    rows, counts = draw(PRIVATE / "passages", ARCHIVE, games, prior)
    digest = write(rows, OUTPUT, verify=args.verify)
    prefixes = (1000, 10000, 20000, 30000, 40000, len(rows))
    print(
        json.dumps(
            dict(
                counts=counts,
                sha256=digest,
                rows=len(rows),
                normalized_windows=len({index.digest(clean_key(r.row["passage"])) for r in rows}),
                prefixes={n: summary(rows[:n]) for n in prefixes if n <= len(rows)},
                cohorts={
                    genre: summary([r for r in rows if r.row["genre"] == genre])
                    for genre in index.LABELS
                },
            ),
            sort_keys=True,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
