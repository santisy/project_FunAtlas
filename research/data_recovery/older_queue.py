"""Select a private Steam passage per new review offline. Report counts only by default."""

import argparse
import csv
import io
import json
import os
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from functools import cache
from hashlib import sha256

from funatlas.studio.reader import no_duplicates
from funatlas.studio.sources import Source, Span
from research.evidence_loop.editions import parent
from research.label_recovery import panel
from research.label_recovery.population import LINKAGE, PANEL
from scripts.studio.field import coverage_draw as draw
from scripts.studio.field import older_capture as capture
from scripts.studio.field import pagination_frame as pagination
from scripts.studio.field import passage_index as index
from scripts.studio.field.capture import MAX_BODY, streams_for
from scripts.studio.field.coverage_draw_rank import signal
from scripts.studio.field.passage_report import require
from scripts.studio.field.release import SENSITIVE
from scripts.studio.field.selection import clean_key, source_for, windows

from .queue import PARENT, file_hash
from .reading import Item
from .receipts import canonical, digest, private_root
from .restore import FOLDER, ROOT
from .run import read_lines

PRIVATE = ROOT / "private"
PUBLIC = pagination.DEST / "older-queue.json"
INVENTORY = FOLDER / "inventory.json"
INVENTORY_SHA256 = "2c267d853eaa3c780fdbfd3e511ed0648053b190a19ff58ec6572169aa4be805"
TOTAL = 2650
REJECTED = ("invalid-record", "out-of-window", "wrong-stratum", "empty-or-oversize")
REASONS = (
    *REJECTED,
    "prior_id",
    "prior_exact",
    "prior_normalized",
    "repeat_id",
    "repeat_exact",
    "repeat_normalized",
    "edited",
    "no_safe_passage",
    "no_novel_passage",
    "eligible",
)


def queue_path(through=None):
    if through is None:
        through = TOTAL
    require(type(through) is int and 1 <= through <= TOTAL, "Invalid stream prefix")
    if through == TOTAL:
        return PRIVATE / "older.jsonl"
    return PRIVATE / f"older-{through}.jsonl"


def _norm(text):
    return sha256(clean_key(text).encode()).digest()


@dataclass(repr=False)
class Mask:
    # Steam dedup already hashes the app and recommendation ID together.
    ids: set[bytes] = field(default_factory=set)
    exact: set[bytes] = field(default_factory=set)
    normalized: set[bytes] = field(default_factory=set)
    prefixes: set[str] = field(default_factory=set)

    def reserve(self, text, sha):
        self.exact.add(bytes.fromhex(sha))
        self.normalized.add(_norm(text))

    def match(self, identity, body, norm):
        if identity in self.ids:
            return "id"
        if body in self.exact or body.hex()[:10] in self.prefixes:
            return "exact"
        if norm in self.normalized:
            return "normalized"
        return None


def _checked(path, expected):
    require(
        path.resolve() == path.absolute()
        and path.stat().st_uid == os.geteuid()
        and not path.stat().st_mode & 0o077
        and file_hash(path) == expected,
        "Private exclusion file changed",
    )
    return read_lines(path)


def _inventory(mask):
    """Cover all queue and holdout passages. Keep dispositions out of selection."""
    require(file_hash(INVENTORY) == INVENTORY_SHA256, "Changed previous inventory")
    previous = json.loads(INVENTORY.read_bytes(), object_pairs_hook=no_duplicates)
    counts = Counter()

    def exclude(source, span, passage):
        require(digest(passage.encode()) == span, "Unbound prior passage")
        mask.exact.add(bytes.fromhex(source))
        mask.reserve(passage, span)

    links = _checked(panel.PRIVATE / "linkage.jsonl", LINKAGE)
    examples = {r["id"]: r["passage"] for r in _checked(panel.PRIVATE / "panel.jsonl", PANEL)}
    for link in links:
        exclude(link["source_sha256"], link["span_sha256"], examples.pop(link["id"]))
    require(not examples, "Incomplete calibration linkage")
    for r in _checked(ROOT / "filter/mapping.jsonl", previous["study"]):
        exclude(r["source"], r["span"], r["passage"])
    for r in _checked(PRIVATE / "confirm.jsonl", previous["confirmation"]):
        exclude(r["source"]["sha256"], r["span"]["sha256"], r["passage"])
    relabel = {r["key"] for r in _checked(PRIVATE / "relabel-draw.jsonl", previous["relabel"])}
    for name in ("fresh", "recover", "extension"):
        path = PRIVATE / f"{name}.jsonl"
        info = previous["queues"][name]
        require(
            info["parent"] == PARENT
            and path.with_suffix(".json").read_bytes() == canonical(info) + b"\n",
            "Earlier queue manifest changed",
        )
        for r in _checked(path, info["queue"]):
            counts[r["app"]] += 1
            relabel.discard(r["key"])
            exclude(r["source"]["sha256"], r["span"]["sha256"], r["passage"])
    require(not relabel and counts.total() == 252836, "Missing prior review or holdout")
    return counts


def _archive_app(folder, app, pages, prior, history, notes):
    """Use every row. _reviews alone loses IDs sharing text and alternate bodies of one ID."""
    captured = {}
    for name in streams_for(folder):
        raw = (folder / f"{name}.json").read_bytes()
        pages.append(digest(raw))
        page = json.loads(raw, object_pairs_hook=no_duplicates)
        require(
            page["app"] == app and page["stream"] == name and page["until"] == index.UNTIL,
            "Wrong previous capture",
        )
        for row in page["records"]:
            sha = row["sha256"]
            for span in notes.pop(sha, ()):
                body = row["text"].encode()
                require(span.check(body), "Missing parent span")
                prior.reserve(body[span.start : span.end].decode(), span.sha256)
            if name == "patch":
                continue
            require(
                row["channel"] == "review" and digest(row["text"].encode()) == sha,
                "Invalid previous review",
            )
            prior.ids.add(bytes.fromhex(row["dedup"]))
            if sha in captured:
                continue
            captured[sha] = None
            prior.reserve(row["text"], sha)
            if row["created"] != row["updated"] and sha[:14] in history.bodies:
                # The index contains only unchanged documents.
                for _, text in windows(
                    row["text"], patch=False, chinese=row["language"] == "schinese"
                ):
                    if index.digest(text)[:10] in prior.prefixes:
                        prior.reserve(text, index.digest(text))
    history.check(app, captured)


def _archive(prior, history, notes):
    root = pagination.INDEX
    require(
        file_hash(root / "manifest.json") == pagination.SEALS["index_manifest_sha256"],
        "Index manifest changed",
    )
    manifest = index._manifest(root)
    require(file_hash(index.BY_GAME) == manifest["by_game_sha256"], "Cohort table changed")
    for genre, games in index._catalog(index.BY_GAME).items():
        pages = []
        for app in sorted(games):
            _archive_app(pagination.archive_path(app), app, pages, prior, history, notes)
        require(
            index.digest("".join(pages)) == manifest["genres"][genre]["capture_sha256"],
            "Previous capture changed",
        )
        # Recover normalized historical windows, including rejected draws and candidate pools.
        with index._open(root, genre) as db:
            for raw, text in db.execute(
                "SELECT d.sha,p.text FROM passages p JOIN documents d ON d.rowid=p.doc ORDER BY p.rowid"
            ):
                if raw.hex()[:14] in history.bodies and index.digest(text)[:10] in prior.prefixes:
                    prior.reserve(text, index.digest(text))


def _state():
    state = parent()
    require(
        state.pack.revision == PARENT and state.original_cutoff == index.CUTOFF,
        "Wrong parent or review cutoff",
    )
    return state.pack


def _prior(pack):
    _, history = draw.frame(draw.PRIVATE)
    history.block_keys()
    prior = Mask(prefixes=history.spans)
    notes = defaultdict(list)
    for source in (*pack.sources.values(), *pack.catalog.values()):
        if source.sha256:
            prior.exact.add(bytes.fromhex(source.sha256))
    for note in pack.notes.values():
        prior.exact.add(bytes.fromhex(note.span.sha256))
        notes[note.digest].append(note.span)
    for proposal in pack.proposals.values():
        prior.exact.update((bytes.fromhex(proposal.source), bytes.fromhex(proposal.span.sha256)))
    previous = _inventory(prior)
    _archive(prior, history, notes)
    require(
        not any(s.channel == "review" and s.sha256 in notes for s in pack.sources.values()),
        "Unresolved parent review",
    )
    return prior, previous


def _score(text, chinese):
    evidence = signal(text, chinese)
    return evidence.score if evidence else 0


def _choose(row, prior, seen):
    """Prefer the strongest novel interaction. Fall back to the longest safe passage."""
    body = row["text"]
    chinese = row["language"] == "schinese"
    best = None
    safe = False
    for pos, text in windows(body, patch=False, chinese=chinese):
        if SENSITIVE.search(text):
            continue
        safe = True
        score = _score(text, chinese)
        # Signal ties follow archive order. Length breaks ties only in the fallback.
        order = (score, 0 if score else len(text))
        if best and order <= best[0]:
            continue
        exact, norm = sha256(text.encode()).digest(), _norm(text)
        if prior.match(None, exact, norm) or seen.match(None, exact, norm):
            continue
        best = order, pos, text
    if not best:
        return ("no_novel_passage" if safe else "no_safe_passage"), None
    (score, _), pos, text = best
    start = len(body[:pos].encode())
    span = Span(start=start, end=start + len(text.encode()), sha256=index.digest(text))
    seen.reserve(text, span.sha256)
    return "eligible", (text, span, score)


def _select(row, prior, seen):
    ident = bytes.fromhex(row["dedup"])
    exact = bytes.fromhex(row["sha256"])
    norm = _norm(row["text"])
    earlier, repeat = prior.match(ident, exact, norm), seen.match(ident, exact, norm)
    if earlier:
        result = "prior_" + earlier, None
    elif repeat:
        result = "repeat_" + repeat, None
    elif row["created"] != row["updated"]:
        result = "edited", None
    else:
        result = _choose(row, prior, seen)
    # Even a duplicate ID can introduce another body, and vice versa. Reserve both after
    # choosing a window so a whole-review passage never masks itself.
    seen.ids.add(ident)
    seen.exact.add(exact)
    seen.normalized.add(norm)
    return result


def _pages(stream):
    """Verify the frozen navigation hint, full cursor chain and short-page termination."""
    require(file_hash(stream.recent_path()) == stream.page_sha256, "Navigation page changed")
    depth = capture.MAX_PAGES
    for n, page in enumerate(capture.pages(capture.ROOT, stream, depth), 1):
        meta = page["origin"]
        following = meta["next"]
        require(
            page.keys()
            == {"app", "stream", "until", "fetched", "received", "records", "rejected", "origin"}
            and meta.keys()
            == {"format", "parent", "page", "through", "request", "first", "last", "next"}
            and (following is None or (isinstance(following, str) and 0 < len(following) <= 8192))
            and page["rejected"].keys() <= set(REJECTED)
            and all(type(v) is int and v > 0 for v in page["rejected"].values())
            and type(page["received"]) is int,
            "Invalid acquisition dispositions",
        )
        previous = stream.min_created
        for row in page["records"]:
            require(
                type(row["created"]) is type(row["updated"]) is int
                and row["created"] <= previous
                and type(row["early"]) is bool
                and re.fullmatch("[0-9a-f]{64}", row["dedup"])
                and row["text"].strip()
                and "\0" not in row["text"]
                and len(row["text"].encode()) <= MAX_BODY,
                "Invalid review metadata",
            )
            previous = row["created"]
        if page["records"] and not page["rejected"]:
            require(
                page["records"][0]["created"] == meta["first"] and previous == meta["last"],
                "Review timestamps disagree with page bounds",
            )
        yield n, page, digest(capture.encode(page))
    for extra in range(n + 1, depth + 1):
        require(
            not capture.page_path(capture.ROOT, stream, extra).exists(), "Unexpected extra page"
        )


def _record(pack, stream, page, locator, choice, rank, priority):
    app = stream.app
    row = page["records"][locator["record"] - 1]
    passage, span, score = choice
    game = pack.games[app].key if app in pack.games else f"g{app}"
    source = source_for(game, row, page["fetched"])
    body = row["text"].encode()
    key = f"{source.key}-{span.sha256[:10]}"
    require(
        pack.catalog[app].status == "released"
        and stream.genre == pack.genres[app]
        and source.created == source.updated
        and span.check(body)
        and body[span.start : span.end] == passage.encode()
        and not SENSITIVE.search(passage),
        "Wrong title or passage binding",
    )
    Item(key, passage).public_safe()
    return dict(
        key=key,
        app=app,
        title=pack.catalog[app].title,
        genre=stream.genre,
        source=source.model_dump(mode="json"),
        span=span.model_dump(mode="json"),
        sample=draw._sample(row),
        passage=passage,
        starting=stream.depth,
        rank=rank,
        priority=priority,
        score=score,
        locator=locator,
    )


@cache
def _replay_inputs():
    # Reuse the public catalog for spot checks. Always reopen the actual private pages.
    return _state(), pagination.frame()


def replay(row) -> Source:
    """Reopen one source and validate its bytes and window. --verify also checks ordering."""
    require(capture.ROOT.is_dir(), "Missing private capture directory")
    private_root(capture.ROOT)
    pack, streams = _replay_inputs()
    loc = row["locator"]
    require(
        loc.keys() == {"ordinal", "page", "record", "page_sha256"}
        and all(
            type(v) is int and v > 0
            for v in (loc["ordinal"], loc["page"], loc["record"], row["rank"], row["priority"])
        )
        and loc["ordinal"] <= len(streams),
        "Invalid source locator",
    )
    stream = streams[loc["ordinal"] - 1]
    pages = list(_pages(stream))
    require(loc["page"] <= len(pages), "Missing source page")
    _, page, checksum = pages[loc["page"] - 1]
    require(
        checksum == loc["page_sha256"] and loc["record"] <= len(page["records"]),
        "Changed page or missing source record",
    )
    original = page["records"][loc["record"] - 1]
    text = row["passage"]
    span = Span.model_validate(row["span"])
    chinese = stream.language == "schinese"
    choice = text, span, _score(text, chinese)
    expected = _record(pack, stream, page, loc, choice, row["rank"], row["priority"])
    pos = len(original["text"].encode()[: span.start].decode())
    require(
        canonical(expected) == canonical(row)
        and (pos, text) in windows(original["text"], patch=False, chinese=chinese),
        "Queue record differs from the archived source",
    )
    return Source.model_validate(expected["source"])


def _prefix(ordinal, pages, output):
    """Never extend a draw if an earlier frozen prefix or its page inputs have changed."""
    path = queue_path(ordinal)
    seal = path.with_suffix(".json")
    if not (seal.exists() or path.exists() or seal.is_symlink() or path.is_symlink()):
        return
    _check_target(seal, private=True)
    _check_target(path, private=True)
    require(seal.is_file() and path.is_file(), "Incomplete frozen prefix")
    saved = json.loads(seal.read_bytes(), object_pairs_hook=no_duplicates)
    require(
        saved["through"] == ordinal
        and saved["parent"] == PARENT
        and saved["pages_sha256"] == pages.hexdigest()
        and file_hash(path) == saved["queue"] == output.hexdigest(),
        "Changed frozen prefix",
    )


def _draw(streams, pack, prior, write):
    stats = defaultdict(Counter)
    seen = Mask()
    sources = set(pack.sources)
    output, pages = sha256(), sha256()
    data = io.BytesIO() if write else None
    priority = size = 0
    for ordinal, stream in enumerate(streams, 1):
        require(ordinal == stream.ordinal, "Incomplete or reordered stream frame")
        counts = stats[stream.app]
        counts["streams"] += 1
        for n, page, checksum in _pages(stream):
            pages.update(checksum.encode("ascii"))
            counts.update(page["rejected"])
            counts.update(pages=1, received=page["received"])
            for i, row in enumerate(page["records"], 1):
                reason, choice = _select(row, prior, seen)
                counts[reason] += 1
                if choice is None:
                    continue
                priority += 1
                loc = dict(ordinal=ordinal, page=n, record=i, page_sha256=checksum)
                item = _record(pack, stream, page, loc, choice, counts["eligible"], priority)
                source = item["source"]["key"]
                require(source not in sources, "Ambiguous Steam source key")
                sources.add(source)
                counts[stream.language] += 1
                counts["scored" if item["score"] else "fallback"] += 1
                raw = canonical(item) + b"\n"
                output.update(raw)
                size += len(raw)
                if data is not None:
                    data.write(raw)
        if ordinal < len(streams):
            _prefix(ordinal, pages, output)
    return stats, pages.hexdigest(), output.hexdigest(), size, data


def _summary(stats, previous, pages, output, size, games):
    """Publish numeric dispositions for every released game, including those with no stream."""
    fields = ("streams", "pages", "received", *REASONS, "english", "schinese", "scored", "fallback")
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter="\t", lineterminator="\n")
    writer.writerow(("app", "genre", "starting", "previous", *fields))
    total, groups = Counter(), defaultdict(Counter)
    eligible = set()
    require(stats.keys() <= games.keys(), "Unknown app")
    for app, game in sorted(games.items()):
        counts = stats.get(app, Counter())
        require(
            sum(counts[k] for k in REASONS) == counts["received"]
            and counts["english"] + counts["schinese"] == counts["eligible"]
            and counts["scored"] + counts["fallback"] == counts["eligible"],
            "Unaccounted review",
        )
        if counts["eligible"]:
            eligible.add(app)
        genre = game["genre"]
        total.update(counts)
        groups[genre].update({k: counts[k] for k in REASONS})
        writer.writerow(
            (app, genre, game["retained_docs"], previous[app], *(counts[k] for k in fields))
        )
    table = buf.getvalue().encode()
    fresh = eligible - previous.keys()
    zero = {a for a in eligible if games[a]["retained_docs"] == 0}
    result = dict(
        format="funatlas-older-queue-1",
        parent=PARENT,
        cutoff=index.CUTOFF.isoformat(),
        frame_sha256=pagination.FRAME_SHA256,
        inventory_sha256=INVENTORY_SHA256,
        through=total["streams"],
        streams=total["streams"],
        pages=total["pages"],
        pages_sha256=pages,
        received=total["received"],
        captured_games=len(stats),
        queue=output,
        bytes=size,
        games=len(eligible),
        eligible=total["eligible"],
        zero_start=len(zero),
        new_games=len(fresh),
        new_zero=len(fresh & zero),
        distribution={language: total[language] for language in index.LANGUAGES.values()},
        scored=total["scored"],
        fallback=total["fallback"],
        reasons=dict(groups),
        totals={key: total[key] for key in REASONS},
    )
    if total["streams"] == TOTAL:
        result["tsv_sha256"] = digest(table)
    return result, table


def _check_target(path, *, private):
    require(path.resolve() == path.absolute() and not path.is_symlink(), "Unsafe output path")
    if private and path.exists():
        require(
            path.is_file()
            and not path.stat().st_mode & 0o077
            and path.stat().st_uid == os.geteuid(),
            "Insecure private file",
        )


def build(through=None, *, write=False, verify=False):
    """Read only unless write=True. A full run also seals the public counts and app table."""
    require(not (write and verify), "Choose either write or verify")
    path = queue_path(through)
    streams = pagination.frame()
    require(len(streams) == TOTAL, "Incomplete stream frame")
    streams = streams[:through]
    require(capture.ROOT.is_dir() and PRIVATE.is_dir(), "Missing private input directory")
    for folder in (capture.ROOT, PRIVATE):
        private_root(folder)
    _check_target(path, private=True)
    if verify:
        require(path.is_file(), "No frozen draw to verify")
    # Fail fast while a prefix is still being collected.
    list(_pages(streams[-1]))
    pack = _state()
    prior, previous = _prior(pack)
    stats, pages, output, size, data = _draw(streams, pack, prior, write)
    result, table = _summary(stats, previous, pages, output, size, pagination._games())
    if not (write or verify):
        return result
    files = {path.with_suffix(".json"): canonical(result) + b"\n"}
    if len(streams) == TOTAL:
        files[PUBLIC.with_suffix(".tsv")] = table
        files[PUBLIC] = (json.dumps(result, indent=2, sort_keys=True) + "\n").encode()
    for target, raw in files.items():
        _check_target(target, private=target.parent == PRIVATE)
        if verify or target.exists():
            require(target.read_bytes() == raw, "Changed manifest or public table")
    if write:
        panel.same_or_new(path, data.getvalue())
    require(path.stat().st_size == size and file_hash(path) == output, "Changed private queue")
    if write:
        for target, raw in files.items():
            panel.same_or_new(target, raw)
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--through", type=int, help="Last complete stream ordinal, inclusive")
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument(
        "--write", action="store_true", help="Seal a new queue or compare existing files"
    )
    mode.add_argument(
        "--verify", action="store_true", help="Rebuild and compare a frozen draw offline"
    )
    args = cli.parse_args()
    if args.through is not None and not 1 <= args.through <= TOTAL:
        cli.error(f"--through must be between 1 and {TOTAL}")
    os.umask(0o077)
    result = build(args.through, write=args.write, verify=args.verify)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
