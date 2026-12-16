"""Offline coverage extension. Use only source metadata, safety filters and passage lengths."""

import argparse
import hashlib
import json
import math
import os
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace
from itertools import groupby
from pathlib import Path

from funatlas.studio.reader import no_duplicates

from . import coverage_draw as draw
from . import passage_index as index
from .coverage_draw_rank import Choice, Signal
from .passage_report import require
from .release import SENSITIVE
from .selection import UNSAFE, clean_key, windows

OUTPUT = draw.OUTPUT.with_name("extension.jsonl")
MAPPING = draw.CACHE / "v05-data/filter/mapping.jsonl"
COVERAGE_SHA = "1bf9ea6938a657dc9afd843222ab943cf48666451c709d4453ae85d85712ee9e"
# SHA-256 of the ordered ASCII source/span digest pairs. No judgments enter this check.
STUDY_SHA = "5fc712726d9541a30ca140e2853036e0e807ced26dabe61c48de98383f136f86"
ZERO = Signal(0, 0, False, False, False)


def _norm(text: str) -> bytes:
    return hashlib.sha256(clean_key(text).encode()).digest()


def _private(path: Path):
    require(
        path.is_file()
        and not path.is_symlink()
        and not path.stat().st_mode & 0o077
        and not path.parent.is_symlink()
        and not path.parent.stat().st_mode & 0o077,
        "Expected a private input file",
    )


def _study(path: Path) -> set[tuple[str, str]]:
    _private(path)
    pairs = set()
    seal = hashlib.sha256()
    with path.open("rb") as stream:
        for line in stream:
            item = json.loads(line, object_pairs_hook=no_duplicates)
            source, span = item["source"], item["span"]
            require(
                all(re.fullmatch("[a-f0-9]{64}", h) for h in (source, span)),
                "Invalid study locator",
            )
            pairs.add((source, span))
            seal.update((source + span).encode("ascii"))
    require(len(pairs) == 720 and seal.hexdigest() == STUDY_SHA, "Study locators changed")
    return pairs


@dataclass
class Mask:
    history: draw.History
    recent: set[tuple[str, str]] = field(default_factory=set)
    normalized: set[bytes] = field(default_factory=set, repr=False)
    coverage_games: set[int] = field(default_factory=set)

    def working_copy(self):
        """Replay with the same frozen inputs without mutating a caller's exclusion sets."""
        prior = replace(
            self.history, bodies=self.history.bodies.copy(), spans=self.history.spans.copy()
        )
        prior.block_keys()
        out = replace(self, history=prior, normalized=self.normalized.copy())
        for source, span in self.recent:
            out.reserve(source, span)
        return out

    def blocked(self, sha: str) -> bool:
        # Check both directions. A complete short review can also be a longer review's passage.
        return sha[:14] in self.history.bodies or sha[:10] in self.history.spans

    def reserve(self, source: str, span: str):
        self.history.bodies.add(source[:14])
        self.history.spans.add(span[:10])


def inputs(coverage: Path, mapping: Path, history: draw.History) -> Mask:
    _private(coverage)
    require(index._file_hash(coverage) == COVERAGE_SHA, "Previous private draw changed")
    mask = Mask(history, _study(mapping))
    with coverage.open("rb") as stream:
        for line in stream:
            row = json.loads(line, object_pairs_hook=no_duplicates)
            mask.recent.add((row["source"]["sha256"], row["span"]["sha256"]))
            mask.coverage_games.add(row["app"])
    return mask


def _capture(archive: Path, genre: str) -> Path:
    return archive / ("steam" if genre == "deckbuilder" else "casual-steam")


def _historical(root, archive, catalog, mask):
    """Find normalized copies across games before selecting the first game in the index."""
    pending = mask.recent.copy()
    for genre, apps in catalog.items():
        capture = _capture(archive, genre)
        pages = []
        for app in sorted(apps):
            for row, _ in index._reviews(capture, app, pages):
                if row["sha256"][:14] not in mask.history.bodies:
                    continue
                mask.normalized.add(_norm(row["text"]))
                # Edited historical reviews do not appear in the unchanged-only index.
                if row["updated"] != row["created"]:
                    parts = windows(row["text"], patch=False, chinese=row["language"] == "schinese")
                    for _, text in parts:
                        if index.digest(text)[:10] in mask.history.spans:
                            mask.normalized.add(_norm(text))
        expected = index._manifest(root)["genres"][genre]
        require(index.digest("".join(pages)) == expected["capture_sha256"], "Archive hash changed")
        with index._open(root, genre) as db:
            query = "SELECT d.sha, p.text FROM passages p JOIN documents d ON d.rowid=p.doc ORDER BY p.rowid"
            for raw, text in db.execute(query):
                source = raw.hex()
                if source[:14] not in mask.history.bodies:
                    continue
                digest = index.digest(text)
                if digest[:10] in mask.history.spans:
                    mask.normalized.add(_norm(text))
                    pending.discard((source, digest))
    require(not pending, "Prior source/span pair missing from the index")


def longest(app, row, parts, mask, stats):
    """Rank eligible contiguous windows by code-point length and original byte start."""
    source = row["sha256"]
    if mask.blocked(source):
        stats["known_digest"] += 1
        return None
    body_norm = _norm(row["text"])
    if body_norm in mask.normalized:
        stats["known_normalized_body"] += 1
        return None
    safe = False
    for start, text in sorted(parts, key=lambda pair: (-len(pair[1]), pair[0])):
        if SENSITIVE.search(text) or UNSAFE.search(text):
            continue
        safe = True
        hit = index._hit(app, row["language"], text, source, start)
        if mask.blocked(hit.span):
            continue
        normalized = _norm(text)
        if normalized in mask.normalized:
            continue
        mask.normalized.update((normalized, body_norm))
        mask.reserve(source, hit.span)
        return Choice(hit, draw._sample(row), ZERO, frozenset())
    stats["no_novel_passage" if safe else "no_safe_passage"] += 1
    return None


def _app(db, bounds, app, captured, mask, stats):
    groups = db.execute(
        "SELECT p.doc, d.app, d.language, d.sha, p.start, p.text "
        "FROM passages p JOIN documents d ON d.rowid=p.doc "
        "WHERE p.rowid>=? AND p.rowid<? ORDER BY p.rowid",
        bounds,
    )
    seen = set()
    candidates = []
    for _, group in groupby(groups, key=lambda r: r[0]):
        rows = list(group)
        _, game, lang, raw, *_ = rows[0]
        sha = raw.hex()
        require(game == app and sha in captured and sha not in seen, "Wrong indexed review")
        seen.add(sha)
        row, _ = captured[sha]
        require(
            row["updated"] == row["created"] and lang == row["language"],
            "Ineligible indexed review",
        )
        stats["indexed"] += 1
        stats["windows"] += len(rows)
        candidate = longest(app, row, [(r[4], r[5]) for r in rows], mask, stats)
        if candidate:
            candidates.append(candidate)
    return candidates


def _balanced(choices):
    """Diminishing bonuses for language and whole-game vote, no limit or content score."""
    cells = defaultdict(list)
    for choice in choices:
        cells[choice.sample].append(choice)
    for group in cells.values():
        group.sort(key=lambda c: c.hit.sha256, reverse=True)
    counts = Counter()

    def order(sample):
        lang, vote = sample.split("-")
        bonus = 6 / (1 + counts[lang]) + 5 / (1 + counts[vote]) + 3 / (1 + counts[sample])
        return -bonus, cells[sample][-1].hit.sha256

    while cells:
        sample = min(cells, key=order)
        counts.update([sample, *sample.split("-")])
        yield cells[sample].pop()
        if not cells[sample]:
            del cells[sample]


def _rank(game, choices, captured):
    depth = min(20, game.retained + game.extra)
    offset = round(16 * math.log2(1 + depth)) + 2 * min(6, len(choices).bit_length() - 1)
    for rank, choice in enumerate(_balanced(choices), 1):
        hit = choice.hit
        source, span = draw._replay(choice, *captured[hit.sha256])
        row = dict(
            key=hit.key,
            genre=game.genre,
            app=hit.app,
            title=game.title,
            source=source.model_dump(mode="json"),
            span=span.model_dump(mode="json"),
            sample=choice.sample,
            passage=hit.text,
            rank=rank,
            priority=0,
            score=0,
        )
        yield draw.Ranked(offset + 15 * (rank - 1), game.retained, ZERO, row)


def extend(root: Path, archive: Path, games, mask: Mask, by_game: Path = index.BY_GAME):
    manifest = index._manifest(root)
    require(manifest["by_game_sha256"] == index._file_hash(by_game), "Cohort table changed")
    catalog = index._catalog(by_game)
    require(
        {a: g for g, apps in catalog.items() for a in apps}
        == {a: r.genre for a, r in games.items()},
        "Released game frame mismatch",
    )
    mask = mask.working_copy()
    _historical(root, archive, catalog, mask)
    ranked = []
    stats = Counter()
    for genre, apps in catalog.items():
        capture, pages = _capture(archive, genre), []
        expected = manifest["genres"][genre]
        before = stats.copy()
        with index._open(root, genre) as db:
            bounds = {app: (first, stop) for app, first, stop in db.execute("SELECT * FROM games")}
            require(bounds.keys() == apps.keys(), "Cohort mismatch")
            for app, (count, total) in sorted(apps.items()):
                start = len(pages)
                captured = {
                    r["sha256"]: (r, fetched) for r, fetched in index._reviews(capture, app, pages)
                }
                require(
                    len(captured) == total and len(pages) == start + count, "Capture totals changed"
                )
                mask.history.check(app, captured)
                choices = _app(db, bounds[app], app, captured, mask, stats)
                ranked.extend(_rank(games[app], choices, captured))
        require(index.digest("".join(pages)) == expected["capture_sha256"], "Archive hash changed")
        for key, metric in (("windows", "passages"), ("indexed", "documents")):
            require(
                stats[key] - before[key]
                == sum(expected[lang][metric] for lang in index.LANGUAGES.values()),
                "Index totals changed",
            )
    ranked.sort(key=lambda r: (r.order, r.row["source"]["sha256"], r.row["app"]))
    require(len(ranked) == len({r.row["key"] for r in ranked}), "Duplicate passage key")
    for i, item in enumerate(ranked, 1):
        item.row["priority"] = i
    return ranked, stats


def summary(rows, coverage_games):
    out = draw.summary(rows)
    for name in ("response", "linked", "personal"):
        del out[name]
    out["new_games"] = len({r.row["app"] for r in rows} - coverage_games)
    out["new_zero"] = len({r.row["app"] for r in rows if not r.depth} - coverage_games)
    return out


def main():
    os.umask(0o077)
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--verify", action="store_true", help="Rebuild and compare every byte read-only"
    )
    args = cli.parse_args()
    games, history = draw.frame(draw.PRIVATE)
    mask = inputs(draw.OUTPUT, MAPPING, history)
    rows, stats = extend(draw.PRIVATE / "passages", draw.ARCHIVE, games, mask)
    digest = draw.write(rows, OUTPUT, verify=args.verify)
    prefixes = (1000, 10000, 20000, 40000, 100000, len(rows))
    print(
        json.dumps(
            dict(
                counts=stats,
                rows=len(rows),
                sha256=digest,
                cohorts={
                    g: summary([r for r in rows if r.row["genre"] == g], mask.coverage_games)
                    for g in index.LABELS
                },
                prefixes={
                    n: summary(rows[:n], mask.coverage_games) for n in prefixes if n <= len(rows)
                },
            ),
            sort_keys=True,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
