"""Measure private, byte-disjoint alternatives to the first v0.4 review passage offline."""

import argparse
import csv
import json
import os
import sqlite3
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path

from funatlas.flash import request_digest
from funatlas.studio.reader import no_duplicates
from funatlas.studio.sources import Span
from research.label_recovery import panel, population
from scripts.studio.field import coverage_draw as draw
from scripts.studio.field import older_capture as capture
from scripts.studio.field import pagination_frame as pagination
from scripts.studio.field import passage_index as index
from scripts.studio.field import passage_report as report
from scripts.studio.field.annotation import propose
from scripts.studio.field.passage_report import require
from scripts.studio.field.release import SENSITIVE
from scripts.studio.field.selection import UNSAFE, Fragment, clean_key, source_for, windows

from . import lead_index, queue, source_validation
from . import older_queue as older
from .reading import Item
from .receipts import canonical, digest
from .restore import FOLDER

OUTPUT = older.PRIVATE / "alternate.jsonl"
PUBLIC = FOLDER / "expansion/alternate-windows.json"
FIELD = report.EVAL / "field"
STUDIES = (
    "steam-spot.tsv",
    "confirmation.tsv",
    "validation.tsv",
    "holds.tsv",
    "casual-validation.tsv",
    "precision-test.tsv",
    "precision-calibration.tsv",
    "split-retries.tsv",
    "diagnosis.tsv",
    "chronology-pilot.tsv",
    "admission-validation.tsv",
    "../dialogue/holdout.tsv",
)
SELECTION = "e8614ea735365203c991dc6ca815781aadf3f4585173a292d8a4a87fe6449b65"
ROSTERS = "6ad3be63f2c15b27a10396c9e82644d957850042a4ef55249239930effd4960b"
PANELS = "4fa5ebb372eef92f09912252060493f2031c866414acff36fa462f9cb3318b3f"
# Independent full replay of windows over every unmodified source, including edits.
LOCATORS = "8ebbcdfa84d3bfcabdc5a825d3947c14f8e62ce663d19119c8427b5aa0c52c7e"
TRIALS = "0c4fd35ca226dfa99649fd68ead18c64a31a018b21d4cbe4c1f3835c577c2a92"
PREVIEWS = {
    1000: "7ff7e5d23eece19285f98e3f5068ef7de1f52ccb75a04d0dac6ce08c9c144507",
    1500: "23ea4273f70a635da4c689bfbc9f697f90f8f9b8aa6d3f024ca61c13412ec82a",
}


def _json(path):
    return json.loads(path.read_bytes(), object_pairs_hook=no_duplicates)


def _seal(paths, expected):
    require(
        digest(b"".join(bytes.fromhex(queue.file_hash(p)) for p in paths)) == expected,
        "Historical sample inputs changed",
    )


@dataclass(repr=False)
class Exclusions:
    # Prior passages and protected documents. Never add an eligible sample's own body here.
    prior: older.Mask = field(default_factory=older.Mask)
    # Every raw body, including rows hidden by the first-occurrence rule and later re-fetches.
    bodies: set[bytes] = field(default_factory=set)
    identities: set[bytes] = field(default_factory=set)
    repeats: set[bytes] = field(default_factory=set)

    def observe(self, row):
        body, ident = bytes.fromhex(row["sha256"]), bytes.fromhex(row["dedup"])
        require(
            row["channel"] == "review"
            and len(ident) == 32
            and index.digest(row["text"]) == row["sha256"],
            "Invalid archived review",
        )
        if ident in self.identities:
            self.repeats.add(ident)
        self.identities.add(ident)
        pieces = {body, older._norm(row["text"])}
        self.repeats.update(self.bodies & pieces)
        self.bodies.update(pieces)

    def reused(self, row):
        sha = bytes.fromhex(row["sha256"])
        norm = older._norm(row["text"])
        tokens = (bytes.fromhex(row["dedup"]), sha, norm)
        return not self.repeats.isdisjoint(tokens) or self.known(sha, norm)

    def known(self, sha, norm):
        return (
            self.prior.match(None, sha, norm) is not None
            or norm in self.prior.exact
            or sha in self.prior.normalized
        )

    def passage_seen(self, sha, norm):
        return self.known(sha, norm) or sha in self.bodies or norm in self.bodies


def _reserve(prior, sha, span, text):
    require(index.digest(text) == span, "Unbound exclusion passage")
    prior.exact.add(bytes.fromhex(sha))
    prior.reserve(text, span)


def _inventory(prior):
    # Use sealed queue bytes, including all study cohorts. Never open the mutable routing DB.
    plan, _ = lead_index._plan(False)
    _, trials = lead_index._masks(plan, False)
    previous = older._inventory(prior)
    require(all(bytes.fromhex(s) in prior.exact for s in trials), "Trial outside inventory")
    # Include screened-out rows and all 17,195 unresolved sources before filtering.
    for name, path in (
        ("recover", queue.RAW),
        ("fresh", queue.FRESH),
        ("extension", queue.EXTENSION),
    ):
        for raw in older._checked(path, plan["queues"][name]["source"]):
            r = queue.convert(raw, name == "recover")
            _reserve(prior, r["source"]["sha256"], r["span"]["sha256"], r["passage"])
    require(digest(canonical(sorted(trials))) == TRIALS, "Trial mask changed")
    return set(previous)


def _older_receipt(through):
    path = older.queue_path(through)
    receipt = path.with_suffix(".json")
    for p in (path, receipt):
        lead_index._private(p)
    info = _json(receipt)
    if through == older.TOTAL:
        require(
            info == _json(older.PUBLIC)
            and info["tsv_sha256"] == queue.file_hash(older.PUBLIC.with_suffix(".tsv")),
            "Unsealed older queue",
        )
    else:
        require(queue.file_hash(receipt) == PREVIEWS[through], "Changed older preview")
    require(
        info["format"] == "funatlas-older-queue-1"
        and info["parent"] == queue.PARENT
        and info["inventory_sha256"] == older.INVENTORY_SHA256
        and info["frame_sha256"] == pagination.FRAME_SHA256
        and info["through"] == info["streams"] == through
        and receipt.read_bytes() == canonical(info) + b"\n",
        "Incorrect older receipt",
    )
    return path, info


def _older(mask, streams, path, info):
    # Cover all bodies and identities even when a row failed the older selection.
    pages = sha256()
    for stream in streams[: info["through"]]:
        for _, page, checksum in older._pages(stream):
            pages.update(checksum.encode("ascii"))
            for record in page["records"]:
                mask.observe(record)
    require(pages.hexdigest() == info["pages_sha256"], "Changed older capture")
    games = Counter()
    for row in older._checked(path, info["queue"]):
        sha = row["source"]["sha256"]
        require(bytes.fromhex(sha) in mask.bodies, "Missing older source")
        _reserve(mask.prior, sha, row["span"]["sha256"], row["passage"])
        games[row["app"]] += 1
    require(
        games.total() == info["eligible"] and len(games) == info["games"], "Older coverage changed"
    )
    return set(games)


def _releases(prior, pack):
    spans = defaultdict(list)
    for src in (*pack.sources.values(), *pack.catalog.values()):
        prior.exact.add(bytes.fromhex(src.sha256))
    for note in pack.notes.values():
        prior.exact.add(bytes.fromhex(note.span.sha256))
        if pack.sources[note.source].channel == "review":
            spans[note.digest].append(note.span)
    for p in pack.proposals.values():
        prior.exact.update((bytes.fromhex(p.source), bytes.fromhex(p.span.sha256)))
    # Subsequent public review supplements must be covered by the protected inventories.
    for path in sorted(Path("eval/v05/reviews").glob("*/update-*.json")):
        meta = _json(path.parent / "manifest.json")
        require(
            meta["baseline"] == queue.PARENT and meta["files"][path.name] == queue.file_hash(path),
            "Changed review supplement",
        )
        for item in _json(path)["observations"]:
            require(
                bytes.fromhex(item["source"]["sha256"]) in prior.exact
                and bytes.fromhex(item["note"]["span"]["sha256"]) in prior.exact,
                "Unmasked release",
            )
    return spans


def _panels(prior, spans):
    """All slots, including rejected leads. Only their full byte locators enter the mask."""
    trace = draw.FOLLOWUP / "trace.json"
    prospect = draw.FOLLOWUP.parent / "prospect.json"
    _seal(
        (
            trace,
            prospect,
            draw.FOLLOWUP / "selection.json",
            draw.FOLLOWUP / "update.json",
            draw.TRIALS / "development/update.json",
            draw.TRIALS / "prospective/update.json",
        ),
        PANELS,
    )
    hits = [h for group in _json(trace).values() for h in group["examples"]]
    hits.extend(
        h for p in _json(prospect)["panels"] for k in ("question", "expanded") for h in p[k]
    )
    require(len(hits) == 180, "Incomplete maker roster")
    for name, (count, size, seal) in draw.PANELS.items():
        files = sorted((draw.PRIVATE / name / "accounts").glob("*/leads.json"))
        before, checksum = len(hits), sha256()
        for path in files:
            lead_index._private(path)
            raw = path.read_bytes()
            checksum.update(raw)
            hits.extend(json.loads(raw, object_pairs_hook=no_duplicates)["pool"])
        require(
            len(files) == count and len(hits) - before == size and checksum.hexdigest() == seal,
            "Changed lead pool",
        )
    for hit in hits:
        sha = hit["sha256"]
        prior.exact.add(bytes.fromhex(sha))
        spans[sha].append(Span(start=hit["start"], end=hit["end"], sha256=hit["span"]))


@dataclass(frozen=True, slots=True)
class Original:
    batch: str
    sample: str
    exclusion: str
    skipped: bool = False


def _ledgers():
    seal = panel.HERE / "seal.json"
    require(
        queue.file_hash(seal) == SELECTION
        and population.input_seals() == _json(seal)["inputs_sha256"],
        "Historical input seal mismatch",
    )
    _seal([FIELD / name for name in STUDIES], ROSTERS)
    studies = set()
    for name in STUDIES:
        with (FIELD / name).open(newline="") as f:
            for r in csv.DictReader(f, delimiter="\t"):
                studies.add(r.get("key", r.get("review")).rsplit("-", 1)[0])
    calls = {}
    for r in report.lines(FIELD / "receipts.jsonl"):
        if "batch" in r:
            require(r["batch"] not in calls, "Duplicate batch")
            calls[r["batch"]] = r["calls"][0]["input_sha256"]
    originals = {}
    with (FIELD / "decisions.tsv").open(newline="") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            if not r["sample"].startswith(("en-", "zh-")):
                continue
            key = r["key"]
            require(
                (r["assessment"] == "pass") == (r["outcome"] != "filtered")
                and r["batch"] in calls
                and key not in originals,
                "Unbound first draw",
            )
            reason = ""
            if r["assessment"] == "pass":
                reason = "initial_pass"
            elif r["assessment"] in {"unsafe", "language-or-safety", "duplicate-id"}:
                reason = "flagged"
            elif key.rsplit("-", 1)[0] in studies:
                reason = "study"
            originals[key] = Original(r["batch"], r["sample"], reason, r["assessment"] == "skipped")
    require(len(originals) == 105686, "Changed first draw")
    return originals, calls


def _captured(app, pages, mask, spans):
    """Retain first occurrences using passage_index rules. Observe every raw identity separately."""
    folder = pagination.archive_path(app)
    captured, ids, bodies = {}, set(), set()
    for stream in index.streams_for(folder):
        path = folder / (stream + ".json")
        older._check_target(path, private=True)
        raw = path.read_bytes()
        pages.append(digest(raw))
        page = json.loads(raw, object_pairs_hook=no_duplicates)
        require(
            page["app"] == app
            and page["stream"] == stream
            and page["until"] == index.UNTIL
            and page["received"] == len(page["records"]) + sum(page["rejected"].values()),
            "Changed capture page",
        )
        for row in page["records"]:
            sha = row["sha256"]
            if stream != "patch":
                mask.observe(row)
                for span in spans.pop(sha, ()):
                    body = row["text"].encode()
                    require(span.check(body), "Unbound published or experimental passage")
                    mask.prior.reserve(body[span.start : span.end].decode(), span.sha256)
            ident = row.get("dedup", row.get("gid", sha))
            if ident in ids or sha in bodies:
                continue
            ids.add(ident)
            bodies.add(sha)
            if stream != "patch":
                captured[sha] = row, page["fetched"]
    return captured


def _parts(row):
    chinese = row["language"] == "schinese"
    previous = start = 0
    for pos, text in windows(row["text"], patch=False, chinese=chinese):
        start += len(row["text"][previous:pos].encode())
        previous = pos
        yield Span(start=start, end=start + len(text.encode()), sha256=index.digest(text)), text


def _indexed(db, bounds, app, history):
    """Only keep indexed windows with a historical source and passage prefix.

    Repeated positions are significant. The capture, index and independent direct replay
    have separate seals. We still check every recovered passage against its source bytes.
    """
    rows = db.execute(
        "SELECT d.app,d.sha,p.start,p.text FROM passages p JOIN documents d ON d.rowid=p.doc "
        "WHERE p.rowid >= ? AND p.rowid < ? ORDER BY p.rowid",
        bounds,
    )
    found = defaultdict(list)
    for game, raw, start, text in rows:
        require(game == app, "Wrong game in passage index")
        sha = raw.hex()
        if sha[:14] not in history.bodies:
            continue
        matches = found[sha]
        full = index.digest(text)
        if full[:10] in history.spans:
            span = Span(start=start, end=start + len(text.encode()), sha256=full)
            matches.append((span, text))
    return found


def _compare_index(indexed, captured, prefixes):
    """Recompute every historical window location independently of the sealed SQLite files."""
    for sha, saved in indexed.items():
        row, _ = captured[sha]
        rebuilt = [(s, t) for s, t in _parts(row) if s.sha256[:10] in prefixes]
        require(saved == rebuilt, "Index disagrees with direct replay")


def _original(row, suffix, prior, indexed=None):
    """A short digest alone cannot choose among two byte positions with identical text."""
    # Edited sources are deliberately absent from the index.
    parts = _parts(row) if indexed is None else indexed
    matches = [(s, text) for s, text in parts if s.sha256[:10] == suffix]
    require(matches and len({s.sha256 for s, _ in matches}) == 1, "Unresolved original passage")
    span, text = matches[0]
    body = row["text"].encode()
    require(
        all(s.check(body) and body[s.start : s.end] == t.encode() for s, t in matches),
        "Original byte binding changed",
    )
    prior.reserve(text, span.sha256)
    return span, text, len(matches)


def _batch(batch, fragments, expected):
    # Recompute a digest locally. No provider client, cached answer or score is used.
    require(
        index.digest("/".join(f.key for f in fragments)) == batch
        and request_digest(propose(fragments)) == expected,
        "Original submission digest changed",
    )


@dataclass(slots=True, repr=False)
class Candidate:
    app: int
    row: dict
    fetched: str
    previous: Span
    skipped: bool = False


def _sample(app, game, history, captured, indexed, original, calls, mask, seal, stats):
    history.check(app, captured)
    name = history.names.get(app, f"g{app}")
    lookup = {f"{name}-r{sha[:14]}": sha for sha in captured}
    batches = defaultdict(list)
    for key in history.followup.get(app, []):
        (sha,) = report.resolve(app, name, [key], captured, history.aliases)
        mask.prior.exact.add(bytes.fromhex(sha))
        _original(captured[sha][0], key.rsplit("-", 1)[1], mask.prior, indexed.get(sha))
    for key in history.samples.get(app, []):
        ref, suffix = key.rsplit("-", 1)
        alias = history.aliases.get(ref)
        sha = alias[1] if alias else lookup[ref]
        row, fetched = captured[sha]
        edited = row["created"] != row["updated"]
        require((sha in indexed) == (not edited), "Sample and unchanged index disagree")
        span, text, matches = _original(row, suffix, mask.prior, indexed.get(sha))
        seal.update(canonical([app, sha, span.sha256, span.start, span.end, matches]) + b"\n")
        stats["sampled"] += 1
        record = original.pop(key, None)
        if record:
            stats["filtered"] += record.exclusion != "initial_pass"
            stats["skipped"] += record.skipped
            source = source_for(name, row, fetched)
            if alias:
                source = source.model_copy(update={"key": ref})
            require(
                draw._sample(row) == record.sample.replace("-recent", ""),
                "Wrong prior language or vote",
            )
            batches[record.batch].append(
                Fragment(source, span, text, record.sample, 0, game.title, genre=game.genre)
            )
        reason = record.exclusion if record else "historical_packet"
        if edited:
            reason = "edited"
        elif alias or sha in history.approved[app]:
            reason = "approved_or_alias"
        elif not reason and matches > 1:
            reason = "ambiguous_original"
        elif not reason and span.sha256 == sha:
            reason = "no_disjoint"
        elif not reason and bytes.fromhex(sha) in mask.prior.exact:
            reason = "other_exposure"
        if reason:
            stats[reason] += 1
            mask.prior.exact.add(bytes.fromhex(sha))
        else:
            yield Candidate(app, row, fetched, span, record.skipped)
    for batch, fragments in batches.items():
        _batch(batch, fragments, calls.pop(batch))
        stats["bound_batches"] += 1


def _history(games, history, mask, spans, *, direct=False):
    original, calls = _ledgers()
    seal = sha256()
    history.block_keys()
    mask.prior.prefixes.update(history.spans)
    for _, sha in history.aliases.values():
        mask.prior.exact.add(bytes.fromhex(sha))
    require(
        queue.file_hash(pagination.INDEX / "manifest.json")
        == pagination.SEALS["index_manifest_sha256"],
        "Changed index manifest",
    )
    manifest = index._manifest(pagination.INDEX)
    require(queue.file_hash(index.BY_GAME) == manifest["by_game_sha256"], "Changed catalog")
    stats = defaultdict(Counter)
    candidates = []
    for genre, apps in index._catalog(index.BY_GAME).items():
        pages = []
        with index._open(pagination.INDEX, genre) as db:
            bounds = {a: (start, stop) for a, start, stop in db.execute("SELECT * FROM games")}
            require(bounds.keys() == apps.keys(), "Incomplete passage index")
            for app, (count, total) in sorted(apps.items()):
                indexed = _indexed(db, bounds[app], app, history)
                before = len(pages)
                captured = _captured(app, pages, mask, spans)
                if direct:
                    _compare_index(indexed, captured, history.spans)
                require(
                    len(pages) == before + count
                    and len(captured) == total
                    and games[app].genre == genre,
                    "Changed capture size or cohort",
                )
                candidates.extend(
                    _sample(
                        app,
                        games[app],
                        history,
                        captured,
                        indexed,
                        original,
                        calls,
                        mask,
                        seal,
                        stats[app],
                    )
                )
                depth = pagination._games()[app]
                require(
                    stats[app]["sampled"] == depth["sampled_docs"]
                    and stats[app]["sampled"] - stats[app]["edited"]
                    == depth["sampled_unchanged_docs"],
                    "Historical sample totals changed",
                )
        require(
            index.digest("".join(pages)) == manifest["genres"][genre]["capture_sha256"],
            "Archive changed",
        )
    require(
        not original
        and not spans
        and stats.keys() == games.keys()
        and seal.hexdigest() == LOCATORS
        and sum(c["bound_batches"] for c in stats.values()) == 16008,
        "Incomplete or changed historical sample",
    )
    return candidates, stats, seal.hexdigest()


def _unique(body, passage):
    start = body.find(passage)
    return start >= 0 and start == body.rfind(passage)


def _choose(candidate, mask):
    row = candidate.row
    body = row["text"]
    if candidate.previous.sha256 == row["sha256"]:
        return "no_disjoint", None
    if SENSITIVE.search(body) or UNSAFE.search(body):
        return "unsafe", None
    if mask.reused(row):
        return "repeated", None
    reason, best = "no_disjoint", None
    old = candidate.previous
    body_key = clean_key(body)
    raw = body.encode()
    require(old.check(raw), "Unbound previous position")
    if not _unique(body_key, clean_key(raw[old.start : old.end].decode())):
        return "ambiguous_original", None
    for span, passage in _parts(row):
        if span.start < old.end and old.start < span.end:
            continue
        reason = "no_novel"
        if SENSITIVE.search(passage) or UNSAFE.search(passage):
            continue
        normalized = clean_key(passage)
        if not _unique(body_key, normalized):
            continue
        if mask.passage_seen(bytes.fromhex(span.sha256), sha256(normalized.encode()).digest()):
            continue
        score = older._score(passage, row["language"] == "schinese")
        order = score, 0 if score else len(passage)
        if best is None or order > best[0]:
            best = order, span, passage
    if best is None:
        return reason, None
    (score, _), span, passage = best
    mask.prior.reserve(passage, span.sha256)
    return "scored" if score else "fallback", (score, span, passage)


def _record(candidate, game, name, choice):
    app, row = candidate.app, candidate.row
    score, span, passage = choice
    source = source_for(name, row, candidate.fetched)
    key = f"{source.key}-{span.sha256[:10]}"
    Item(key, passage).public_safe()
    result = dict(
        app=app,
        key=key,
        title=game.title,
        genre=game.genre,
        starting=game.retained,
        sample=draw._sample(row),
        source=source.model_dump(mode="json"),
        passage=passage,
        span=span.model_dump(),
        score=score,
    )
    if name != f"g{app}":
        result["origin_key"] = f"g{app}-r{source.sha256[:14]}-{span.sha256[:10]}"
    return result


def _rank(rows):
    counts = Counter()
    rows.sort(key=lambda r: (-r["score"], r["source"]["sha256"]))
    for row in rows:
        counts[row["app"]] += 1
        row["rank"] = counts[row["app"]]
    rows.sort(key=lambda r: (r["rank"], r["starting"], -r["score"], r["source"]["sha256"]))
    for i, row in enumerate(rows, 1):
        row["priority"] = i


def _select(candidates, games, history, stats, mask):
    rows = []
    for c in candidates:
        reason, choice = _choose(c, mask)
        stats[c.app][reason] += 1
        if choice:
            stats[c.app]["skipped_eligible"] += c.skipped
            name = history.names.get(c.app, f"g{c.app}")
            rows.append(_record(c, games[c.app], name, choice))
    _rank(rows)
    source_validation.verify_sources(rows)
    return rows


def _draw(through, *, direct=False):
    path, receipt = _older_receipt(through)
    games, history = draw.frame(draw.PRIVATE)
    pack, streams = older._replay_inputs()
    mask = Exclusions()
    previous = _inventory(mask.prior)
    previous.update(_older(mask, streams, path, receipt))
    spans = _releases(mask.prior, pack)
    _panels(mask.prior, spans)
    candidates, stats, sampled = _history(games, history, mask, spans, direct=direct)
    rows = _select(candidates, games, history, stats, mask)
    return (
        games,
        stats,
        rows,
        previous,
        dict(
            parent=queue.PARENT,
            through=through,
            complete=through == older.TOTAL,
            inventory_sha256=older.INVENTORY_SHA256,
            trials_sha256=TRIALS,
            older_receipt_sha256=digest(canonical(receipt) + b"\n"),
            sample_sha256=sampled,
            index_manifest_sha256=pagination.SEALS["index_manifest_sha256"],
            studies_sha256=ROSTERS,
            inputs_sha256=SELECTION,
            panels_sha256=PANELS,
        ),
    )


REASONS = (
    "edited",
    "approved_or_alias",
    "historical_packet",
    "initial_pass",
    "flagged",
    "study",
    "ambiguous_original",
    "other_exposure",
    "unsafe",
    "repeated",
    "no_disjoint",
    "no_novel",
    "scored",
    "fallback",
)


def _summary(games, stats, rows, previous, info):
    def group(apps):
        counts = Counter()
        for app in apps:
            c = stats[app]
            require(c["sampled"] == sum(c[k] for k in REASONS), "Unaccounted historical draw")
            counts.update(c)
        zero = {app for app in apps if not games[app].retained}
        scored = {app for app in apps if stats[app]["scored"]}
        selected = scored | {app for app in apps if stats[app]["fallback"]}
        return dict(
            sampled=counts["sampled"],
            filtered=counts["filtered"],
            skipped=counts["skipped"],
            skipped_eligible=counts["skipped_eligible"],
            eligible=counts["scored"] + counts["fallback"],
            games=len(selected),
            zero_games=len(zero),
            zero_start=len(zero & selected),
            zero_rows=sum(stats[a]["scored"] + stats[a]["fallback"] for a in zero),
            scored_games=len(scored),
            scored_zero=len(scored & zero),
            new_games=len(selected - previous),
            new_zero=len((selected - previous) & zero),
            reasons={k: counts[k] for k in REASONS},
        )

    total = group(set(games))
    require(
        total["eligible"]
        == len(rows)
        == len({r["source"]["sha256"] for r in rows})
        == len({r["key"] for r in rows})
        and total["games"] == len({r["app"] for r in rows})
        and total["zero_start"] == len({r["app"] for r in rows if not r["starting"]}),
        "Inconsistent candidate coverage",
    )
    data = b"".join(canonical(row) + b"\n" for row in rows)
    report = dict(
        format="funatlas-alternate-windows-1",
        **info,
        **total,
        bound_batches=sum(c["bound_batches"] for c in stats.values()),
        queue=digest(data),
        bytes=len(data),
        distribution={
            lang: sum(r["source"]["language"] == lang for r in rows)
            for lang in index.LANGUAGES.values()
        },
        by_genre={
            genre: group({a for a, g in games.items() if g.genre == genre})
            for genre in index.LABELS
        },
    )
    return report, data


def _seal_outputs(report, data, write):
    require(report["complete"] is True, "Cannot seal a preview")
    lead_index._directory(OUTPUT.parent)
    files = (
        (OUTPUT, data),
        (OUTPUT.with_suffix(".json"), canonical(report) + b"\n"),
        (PUBLIC, (json.dumps(report, sort_keys=True, indent=2) + "\n").encode()),
    )
    for path, raw in files:
        private = path != PUBLIC
        older._check_target(path, private=private)
        if path.exists() or not write:
            if private:
                lead_index._private(path)
                require(path.stat().st_mode & 0o777 == 0o600, "Invalid private mode")
            require(path.is_file() and path.read_bytes() == raw, "Missing or changed frozen file")
    if write:
        for path, raw in files:
            if not path.exists():
                capture.exclusive(path, raw)
        _seal_outputs(report, data, False)


def build(through=older.TOTAL, *, write=False, verify=False, direct=False):
    require(
        not (write and verify)
        and (through == older.TOTAL or (through in PREVIEWS and not (write or verify))),
        "Use a sealed older snapshot. Only complete draws may be saved or verified",
    )
    summary, data = _summary(*_draw(through, direct=direct or verify))
    if write or verify:
        _seal_outputs(summary, data, write)
    return summary


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--through", type=int, choices=(*PREVIEWS, older.TOTAL), default=older.TOTAL)
    cli.add_argument(
        "--direct",
        action="store_true",
        help="Also recompute historical windows from the captured text",
    )
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true", help="Freeze a full draw once")
    mode.add_argument("--verify", action="store_true", help="Recompute and compare every byte")
    args = cli.parse_args(argv)
    if args.through != older.TOTAL and (args.write or args.verify):
        cli.error("A partial older queue supports only read-only previews")
    os.umask(0o077)
    try:
        summary = build(**vars(args))
    except (
        AttributeError,
        LookupError,
        OSError,
        OverflowError,
        RecursionError,
        sqlite3.Error,
        TypeError,
        ValueError,
    ):
        # Private validation errors may include titles, passages or raw page fields.
        raise SystemExit(
            "Alternate draw failed. Check the snapshot, input seals and permissions."
        ) from None
    print(json.dumps(summary, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
