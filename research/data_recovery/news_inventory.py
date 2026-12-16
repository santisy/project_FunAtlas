"""Rank historical Steam announcement leads offline. Only aggregate counts leave the queue."""

import argparse
import csv
import io
import json
import os
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from hashlib import sha256

from funatlas.studio.genres import LABELS
from funatlas.studio.reader import no_duplicates
from funatlas.studio.sources import Source, Span
from research.label_recovery.panel import same_or_new
from scripts.studio.field import coverage_draw as draw
from scripts.studio.field import pagination_frame as frame
from scripts.studio.field import passage_index as index
from scripts.studio.field.capture import CUTOFF, MAX_BODY, STREAMS
from scripts.studio.field.passage_report import require
from scripts.studio.field.release import SENSITIVE
from scripts.studio.field.selection import (
    FORMATTING,
    UNSAFE,
    Fragment,
    clean_key,
    relevant_release,
    source_for,
    windows,
)

from . import older_queue
from .queue import PARENT, file_hash
from .receipts import canonical, digest, private_root
from .restore import FOLDER, ROOT

PRIVATE = ROOT / "private/news-inventory"
QUEUE = PRIVATE / "candidates.jsonl"
PUBLIC = FOLDER / "expansion/news-inventory.json"
DECISIONS = frame.PLANS.with_name("decisions.tsv")
DECISIONS_SHA = "ba1317d0833c67b1148b0b332fbf0c998257cae9cc441dbab4ac1e23bd86f641"
FORMAT = "funatlas-news-inventory-1"
# Hash of the ordered, private UTF-8 JSONL. A caller cannot supply their own membership seal.
QUEUE_SHA = "a499e26c4cd9520e834e622a7bd862398e8584c22db827eb2f72915ab8d45c63"

# English release cues. Keep the original channel's unknown language and exact private bytes.
EXCLUDE = re.compile(
    r"\b(?:discounts?|sales?|events?|festivals?|giveaways?|contests?|releases? soon|"
    r"watch|streaming|livestream|trailers?|anniversar\w*|promotions?|promos?|community|"
    r"merch\w*|crossovers?|free weekend|coming|upcoming|plans?|planned|planning|soon|"
    r"expect(?:ed|ing)? to|future|should|may|not yet|scheduled|under development|to be released|"
    r"previews?|roadmap|will|won['’]t|would like|might|hopefully|hope to|intend\w*|"
    r"working on|work in progress|to be added|next (?:update|patch|build)|"
    r"betas?|alpha|demos?|prologue|playtests?|experimental|test (?:build|branch|server)|"
    r"kickstarter|supporters?|sponsors?|social media|purchases?|dlcs?|soundtrack|"
    r"steam (?:page|store|keys?|market)|shop now|claim now|redeem|gifts?|gift codes?|"
    r"halloween|christmas|black friday|new year|launch week|holiday|celebrat\w*|promotional|"
    r"patrons?|fan art|sneak peek|next fest|subscriptions?|livestreams?|preorders?|free trial|"
    r"translation\w*|localization\w*|typos?|spelling|gramma\w*|descriptions?|"
    r"crash\w*|freezes?|memory leak|loading times?|frame ?rate|fps|known issues?)\b|"
    r"['’]ll\b|[%％]\s*off\b|[$€£]|\?",
    re.I,
)
PRIVATE_OR_COMMAND = re.compile(
    r"\b(?:handles?|user ?names?|accounts?|e[- ]?mail|address|phone|password|"
    r"profiles?|player ?ids?|names?|chats?|messages?|users?|creators?|authors?|codes?|keys? for|"
    r"uploaded by|submitted by|contributed by|follow me|support team|privacy|invites?|"
    r"contact|join us|thanks?|credits?|reported by|suggested by|shout ?out|"
    r"reddit|telegram|twitter|instagram|youtube|patreon|facebook|steam ?id|"
    r"ignore (?:all|the)|disregard|override (?:prior|previous)|instructions?|system prompt|output json|assistant|"
    r"suicide|self[- ]?harm|nsfw|sexual\w*|porn\w*)\b|"
    r"\b[\w-]+\.(?:com|net|org|io|me|gg|co|ru|cn|dev)\b|"
    r"\b(?:\d{1,3}\.){3}\d{1,3}\b|[\\`|]|(?:\d[\s.()\-]*){8,}|"
    r"(?:\w+-){2,}\w{4,}|(?:[A-Z\d]{4,}-){2}[A-Z\d]{4,}",
    re.I,
)
# An in-scope headline can still introduce a roadmap or known-issues section.
SECTION = re.compile(
    r"(?:^|\[h[1-6]\]|\[b\]|<h[1-6]>)\s*(?:known issues?|work in progress|"
    r"future (?:changes?|updates?|plans?)|upcoming|coming (?:up|soon|next)|"
    r"next (?:steps?|update|patch|build)|what['’]s next|roadmap|planned|"
    r"still to come|not yet (?:available|implemented)|in development|"
    r"previews?|community (?:news|updates?)|special events?)\b",
    re.I | re.M,
)
REPAIR = re.compile(r"\b(?:fixed|corrected|resolved|prevented|fixes)\b", re.I)
CHANGE = re.compile(
    r"\b(?:now|no longer|added|enabled|disabled|removed|introduced|increased|decreased|"
    r"reduced|raised|lowered|doubled|halved|changed|replaced|adjusted|reworked|"
    r"allowed|extended|shortened|restored|limited|capped|updated|improved)\b",
    re.I,
)
NUMERIC = re.compile(
    r"\bfrom\s+[+-]?\d+(?:\.\d+)?%?(?: [a-z]+){0,2} to [+-]?\d|"
    r"\d%?\s*→\s*[+-]?\d|\bwas\s+[+-]?\d.*\bnow\b.{0,30}\d",
    re.I,
)
CONTRAST = re.compile(r"\b(?:instead of|rather than|previously|formerly|used to)\b", re.I)
TRIGGER = re.compile(
    r"\b(?:when(?:ever)?|after|before|upon|until|while|during|unless|if|every|"
    r"each time|per (?:turn|round|level|second)|at the (?:start|end)|by (?:press|click|hold)ing)\b",
    re.I,
)
ACTION = re.compile(
    r"\b(?:can|cannot|allow\w*|able to|choose|select\w*|pick\w*|draw\w*|discard\w*|"
    r"play(?:ing|ed|s)?|place[ds]?|placing|move[sd]?|moving|jump\w*|drag\w*|"
    r"press\w*|click\w*|tap(?:s|ped|ping)?|hold\w*|release[ds]?|swap\w*|roll\w*|"
    r"reroll\w*|spend\w*|buy\w*|sell\w*|craft\w*|pay\w*|match\w*|merge\w*|"
    r"unlock\w*|equip\w*|complet\w*|finish\w*|collect\w*|build\w*|use[ds]?|using|"
    r"skip\w*|reset\w*|restart\w*|retry\w*|pause[ds]?|undo|return\w*|"
    r"earn\w*|grant\w*|give[sn]?|gain\w*|receiv\w*|restore\w*|recover\w*|"
    r"consum\w*|costs?|lose[sd]?|losing|lost|prevent\w*|reduc\w*|increas\w*|"
    r"trigger\w*|activat\w*|apply|applies|applied|deal\w*|hit\w*|block\w*|"
    r"stack\w*|target\w*|show\w*|display\w*|highlight\w*|reveal\w*)\b",
    re.I,
)
SUBJECTS = {
    "cards and choices": r"cards?|decks?|hands?|discards?|rerolls?|dice|draw pile|relics?",
    "input and feedback": (
        r"buttons?|click\w*|drag\w*|mouse|cursor|controllers?|hotkeys?|keybind\w*|"
        r"touch|tooltips?|hints?|clues?|highlight\w*|indicators?"
    ),
    "timing and recovery": (
        r"timers?|timing|cooldowns?|countdown|checkpoints?|respawn\w*|"
        r"retry|retries|undo|rewind|restart\w*|pause[ds]?|combos?|streaks?"
    ),
    "movement and matching": (
        r"movement|moves?|jump\w*|dodge\w*|speed|collision\w*|hitbox\w*|tiles?|"
        r"grids?|blocks?|pieces?|pawns?|boards?|cells?|matching|platforms?|rows?|columns?"
    ),
    "resources and progression": (
        r"shops?|coins?|gold|money|prices?|costs?|income|energy|mana|stamina|"
        r"resources?|slots?|rewards?|bonuses|bonus|points?|scores?|multiplier\w*|"
        r"prestige|offline|production|customers?|queues?|workers?|orders?|inventory|"
        r"upgrades?|items?|recipes?|experience|xp|objectives?|quests?|achievements?"
    ),
    "targets and effects": (
        r"abilities|ability|skills?|buffs?|debuffs?|effects?|damage|health|hp|shields?|"
        r"healing|attacks?|targets?|statuses|enemies|enemy|boss(?:es)?|triggers?|stacks?"
    ),
    "rounds and stages": r"levels?|rooms?|rounds?|turns?|waves?|stages?|maps?|puzzles?|runs?",
}
MECHANICS = [
    (name, re.compile(r"\b(?:" + words + r")\b", re.I)) for name, words in SUBJECTS.items()
]


def safe(text):
    folded = unicodedata.normalize("NFKC", text)
    return not (
        UNSAFE.search(folded)
        or SENSITIVE.search(folded)
        or PRIVATE_OR_COMMAND.search(folded)
        or any(unicodedata.category(c).startswith("C") for c in text)
    )


def release(title, heading):
    return bool(
        heading.strip()
        and safe(heading)
        and relevant_release(title, heading)
        and not EXCLUDE.search(heading)
    )


def signal(text):
    """Return literal reading cues only. A number or the word 'now' alone is insufficient."""
    if len(text.split()) < 7 or re.match(
        r"^(?:it|that|these|those|they|his|her|its|their)\b", text, re.I
    ):
        return None
    numeric = bool(NUMERIC.search(text))
    repair = bool(REPAIR.search(text))
    if (
        not (repair or CHANGE.search(text) or (numeric and "→" in text))
        or (not repair and re.search(r"\bcould\b", text, re.I))
        or EXCLUDE.search(text)
        or not safe(text)
    ):
        return None
    groups = [(name, rx.findall(text.lower())) for name, rx in MECHANICS]
    hits = {term for _, terms in groups for term in terms}
    actions = set(ACTION.findall(text.lower())) - hits
    trigger = bool(TRIGGER.search(text))
    # A listed noun must have an operation and a second anchor, or a literal numeric change.
    if not hits or (
        not numeric and (not actions or not (trigger or len(hits) >= 2 or re.search(r"\d", text)))
    ):
        return None
    topic = next(name for name, terms in groups if terms)
    cue = "numeric pair" if numeric else "contrast" if CONTRAST.search(text) else "unspecified"
    score = (
        6 * numeric
        + 4 * trigger
        + 3 * (cue == "contrast")
        + 2 * bool(re.search(r"\d", text))
        + min(len(hits), 4)
        + min(len(actions), 3)
        + (not repair)
        + (len(text) <= 230)
        - 3 * (len(text) > 280)
    )
    return dict(topic=topic, comparison=cue, trigger=trigger, repair=repair, score=score)


@dataclass(frozen=True, slots=True)
class Game:
    key: str
    title: str
    genre: str
    release: int | None
    starting: int


@dataclass(repr=False)
class Mask:
    prior: older_queue.Mask = field(default_factory=older_queue.Mask)
    bodies: set = field(default_factory=set)
    ids: set = field(default_factory=set)
    # Resolve every sampled span, including rejections and named legacy sources.
    sampled: dict = field(default_factory=lambda: defaultdict(set))
    archived_spans: dict = field(default_factory=lambda: defaultdict(list))


def _inputs():
    pack = older_queue._state()
    games = frame._games()
    require(
        file_hash(frame.LEDGER) == frame.SEALS["passage_depth_sha256"]
        and file_hash(frame.PLANS) == frame.SEALS["sampling_sha256"]
        and file_hash(DECISIONS) == DECISIONS_SHA
        and pack.catalog.keys() == games.keys()
        and all(
            g.status == "released" and games[a]["genre"] == pack.genres[a]
            for a, g in pack.catalog.items()
        ),
        "Wrong catalog or sampling ledger",
    )
    counts = Counter(pack.apps[key] for key in pack.changes)
    catalog = {
        app: Game(
            pack.games[app].key if app in pack.games else f"g{app}",
            item.title,
            pack.genres[app],
            item.release,
            counts[app],
        )
        for app, item in pack.catalog.items()
    }
    mask = Mask()
    for source in (*pack.sources.values(), *pack.catalog.values()):
        mask.prior.exact.add(bytes.fromhex(source.sha256))
    for source in pack.sources.values():
        if source.gid:
            mask.ids.add(int(source.gid))
    for note in pack.notes.values():
        mask.prior.exact.add(bytes.fromhex(note.span.sha256))
        if note.kind == "change":
            mask.archived_spans[note.digest].append(note.span)
    for proposal in pack.proposals.values():
        mask.archived_spans[proposal.source].append(proposal.span)
        mask.prior.exact.update(
            (bytes.fromhex(proposal.source), bytes.fromhex(proposal.span.sha256))
        )
    with DECISIONS.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            if row["sample"] != "patch":
                continue
            app = int(row["app"])
            source, span = row["key"].rsplit("-", 1)
            if source in pack.sources:
                old = pack.sources[source]
                require(
                    old.channel == "announcement" and old.game == catalog[app].key,
                    "Wrong source alias",
                )
                prefix = old.sha256[:14]
            else:
                prefix = source[-14:]
                require(source == f"{catalog[app].key}-n{prefix}", "Unknown source alias")
            mask.bodies.add(prefix)
            mask.sampled[app, prefix].add(span)
    plans = {}
    with frame.PLANS.open("rb") as f:
        for raw in f:
            row = json.loads(raw, object_pairs_hook=no_duplicates)
            if row["stage"] in ("supplement", "forum"):
                continue
            app = row["app"]
            require(app not in plans and "patch" in row["channels"], "Missing news channel")
            plans[app] = row["channels"]
    require(plans.keys() == catalog.keys(), "Missing news page")
    return catalog, plans, mask


def _private(path):
    info = path.stat()
    require(
        path.resolve() == path.absolute()
        and path.is_file()
        and info.st_nlink == 1
        and info.st_uid == os.geteuid()
        and info.st_mode & 0o777 == 0o600
        and path.parent.stat().st_mode & 0o777 == 0o700
        and path.parent.stat().st_uid == os.geteuid(),
        "Expected a private file",
    )


def _page(raw, app, expected):
    page = json.loads(raw, object_pairs_hook=no_duplicates)
    fetched = datetime.fromisoformat(page["fetched"])
    require(
        page.keys() == {"app", "stream", "until", "received", "fetched", "rejected", "records"}
        and type(page["app"]) is type(page["until"]) is type(page["received"]) is int
        and page["app"] == app
        and page["stream"] == "patch"
        and page["until"] == index.UNTIL
        and type(page["records"]) is list
        and 0 <= page["received"] <= 60
        and page["fetched"] == expected["fetched"]
        and CUTOFF <= fetched < CUTOFF + timedelta(days=1)
        and page["received"] == expected["received"]
        and page["rejected"] == expected["rejected"] == {}
        and page["received"] == len(page["records"]),
        "Wrong announcement page",
    )
    ids, documents = set(), set()
    for row in page["records"]:
        require(
            row.keys() == {"channel", "gid", "language", "created", "updated", "sha256", "text"}
            and row["channel"] == "announcement"
            and row["language"] == "unknown"
            and row["updated"] is None
            and type(row["created"]) is int
            and 0 < row["created"] <= index.UNTIL
            and re.fullmatch(r"[1-9][0-9]{0,19}", row["gid"])
            and "\n" in row["text"]
            and "\0" not in row["text"]
            and len(row["text"].encode()) <= MAX_BODY
            and index.digest(row["text"]) == row["sha256"],
            "Invalid archived announcement",
        )
        if row["gid"] not in ids and row["sha256"] not in documents:
            ids.add(row["gid"])
            documents.add(row["sha256"])
    require(len(ids) == expected["distinct"], "Archive count changed")
    return page


def _read(app, expected, seal=None):
    path = frame.archive_path(app) / "patch.json"
    _private(path)
    raw = path.read_bytes()
    checksum = digest(raw)
    require(seal is None or seal == checksum, "Announcement page changed")
    return _page(raw, app, expected), checksum


def _windows(text):
    heading = text.partition("\n")[0]
    for pos, raw in windows(text, patch=True, chinese=False):
        if pos > len(heading):
            yield pos, raw


def _eligible_windows(text):
    boundary = SECTION.search(text)
    for pos, raw in _windows(text):
        if boundary and pos + len(raw) > boundary.start():
            break
        yield pos, raw


def _body(row):
    # A new heading does not make a reposted body independent evidence.
    return sha256(clean_key(row["text"].partition("\n")[2]).encode()).digest()


def _reserve(mask, app, row, body):
    key = app, row["sha256"][:14]
    if not (
        key[1] in mask.bodies
        or int(row["gid"]) in mask.ids
        or bytes.fromhex(row["sha256"]) in mask.prior.exact
    ):
        return
    mask.ids.add(int(row["gid"]))
    mask.prior.normalized.add(body)
    for span in mask.archived_spans.pop(row["sha256"], ()):
        original = row["text"].encode()
        require(span.check(original), "Archived parent span changed")
        passage = original[span.start : span.end].decode()
        mask.prior.reserve(FORMATTING.sub("", passage), span.sha256)
    pending = mask.sampled.pop(key, set())
    if not pending:
        return
    for _, text in _windows(row["text"]):
        sha = index.digest(text)
        if sha[:10] in pending:
            pending.remove(sha[:10])
            mask.prior.reserve(FORMATTING.sub("", text), sha)
    require(not pending, "Unresolved historical announcement span")


def _archive(catalog, plans, mask):
    """Bind patch pages to the earlier six ordered cohort seals, including companion streams."""
    require(
        file_hash(frame.INDEX / "manifest.json") == frame.SEALS["index_manifest_sha256"],
        "Changed archive manifest",
    )
    manifest = index._manifest(frame.INDEX)
    require(file_hash(index.BY_GAME) == manifest["by_game_sha256"], "Changed discovery cohorts")
    pages, owners, shared = {}, {}, set()
    for genre, group in index._catalog(index.BY_GAME).items():
        hashes = []
        for app in sorted(group):
            require(catalog[app].genre == genre, "Wrong game cohort")
            plan = plans[app]
            page, pages[app] = _read(app, plan["patch"])
            for row in page["records"]:
                body = _body(row)
                for key in (int(row["gid"]), body):
                    if owners.setdefault(key, app) != app:
                        shared.add(key)
                _reserve(mask, app, row, body)
            for stream in STREAMS:
                if stream in plan:
                    if stream == "patch":
                        hashes.append(pages[app])
                    else:
                        path = frame.archive_path(app) / f"{stream}.json"
                        _private(path)
                        hashes.append(file_hash(path))
        stats = manifest["genres"][genre]
        require(
            len(hashes) == stats["pages"]
            and index.digest("".join(hashes)) == stats["capture_sha256"],
            "Archive seal mismatch",
        )
    require(not mask.sampled and pages.keys() == catalog.keys(), "Incomplete historical mask")
    return pages, shared


def _choose(text, prior, seen):
    """Choose the highest-scoring unused window, breaking ties by archive order."""
    best = None
    reason = "no qualifying interaction"
    for pos, raw in _eligible_windows(text):
        cues = signal(raw)
        if cues is None or (best and best[2]["score"] >= cues["score"]):
            continue
        exact, norm = sha256(raw.encode()).digest(), older_queue._norm(raw)
        if prior.match(None, exact, norm) or seen.match(None, exact, norm):
            reason = "repeated or masked passage"
            continue
        best = pos, raw, cues
    if best is None:
        return reason, None
    seen.reserve(best[1], index.digest(best[1]))
    return "selected", best


def _select(game, row, mask, seen, shared):
    gid, sha = int(row["gid"]), bytes.fromhex(row["sha256"])
    body = _body(row)
    previous = mask.prior.match(None, sha, body)
    duplicate = gid in seen.ids or seen.match(None, sha, body)
    if gid in mask.ids or row["sha256"][:14] in mask.bodies or previous:
        result = "historical mask", None
    elif gid in shared or body in shared:
        result = "multiple games", None
    elif duplicate:
        result = "repeated announcement", None
    elif not release(game.title, row["text"].partition("\n")[0]):
        result = "outside release screen", None
    else:
        result = _choose(row["text"], mask.prior, seen)
    # Reserve both, even on duplicates. Do this after choosing so a one-line post is eligible.
    seen.ids.add(gid)
    seen.exact.add(sha)
    seen.normalized.add(body)
    return result


def _record(game, page, record, checksum, choice):
    row = page["records"][record - 1]
    source = source_for(game.key, row, page["fetched"])
    pos, raw, cues = choice
    start = len(row["text"][:pos].encode())
    body = row["text"].encode()
    span = Span(start=start, end=start + len(raw.encode()), sha256=index.digest(raw))
    require(
        span.check(body)
        and body[span.start : span.end] == raw.encode()
        and source.channel == "announcement"
        and source.created
        and source.fetched >= CUTOFF
        and pos > len(row["text"].partition("\n")[0])
        and safe(raw),
        "Wrong announcement passage",
    )
    date = datetime.fromtimestamp(source.created, UTC).date()
    timing = "release date unavailable"
    if game.release:
        timing = (
            "before listed release"
            if date < datetime.fromtimestamp(game.release, UTC).date()
            else "on or after listed release"
        )
    return dict(
        key=f"{source.key}-{span.sha256[:10]}",
        app=page["app"],
        title=game.title,
        genre=game.genre,
        starting=game.starting,
        source=source.model_dump(mode="json"),
        sample="patch",
        locator=dict(record=record, page_sha256=checksum),
        span=span.model_dump(mode="json"),
        passage=raw,
        cues=cues,
        prior=None,
        when=f"Announcement {date}",
        timing=timing,
    )


def _order(rows):
    """Within games, alternate dates. Between games, finish a breadth pass before repeating."""
    rows.sort(key=lambda r: (-r["cues"]["score"], r["span"]["sha256"]))
    dates = Counter()

    def visit(row):
        pair = row["app"], row["when"]
        dates[pair] += 1
        return dates[pair]

    rows.sort(key=visit)
    ranks = Counter()
    for row in rows:
        ranks[row["app"]] += 1
        row["rank"] = ranks[row["app"]]
    rows.sort(key=lambda r: (r["rank"], -r["cues"]["score"], r["starting"], r["span"]["sha256"]))
    for priority, row in enumerate(rows, 1):
        row["priority"] = priority


def _draw():
    catalog, plans, mask = _inputs()
    sampled = sum(map(len, mask.sampled.values()))
    pages, shared = _archive(catalog, plans, mask)
    # Also exclude review documents, prior draws and study masks. Never read review decisions.
    _, history = draw.frame(draw.PRIVATE)
    history.block_keys()
    mask.bodies.update(history.bodies)
    mask.prior.prefixes.update(history.spans)
    older_queue._inventory(mask.prior)
    seen = older_queue.Mask()
    rows, counts = [], Counter()
    for app, game in sorted(catalog.items()):
        page, checksum = _read(app, plans[app]["patch"], pages[app])
        for n, row in enumerate(page["records"], 1):
            reason, choice = _select(game, row, mask, seen, shared)
            counts[reason] += 1
            if choice:
                rows.append(_record(game, page, n, checksum, choice))
    require(
        counts.total() == sum(plan["patch"]["received"] for plan in plans.values())
        and len({r["source"]["key"] for r in rows}) == len(rows) == counts["selected"],
        "Incomplete or duplicate announcement selection",
    )
    _order(rows)
    return rows, counts, sampled, catalog


def _coverage(rows):
    return {
        "leads": len(rows),
        "games": len({r["app"] for r in rows}),
        "games_without_parent_changes": len({r["app"] for r in rows if not r["starting"]}),
        "games_with_multiple_dates": sum(
            n > 1 for n in Counter(a for a, _ in {(r["app"], r["when"]) for r in rows}).values()
        ),
    }


def _summary(rows, counts, sampled, catalog, seal):
    return dict(
        format=FORMAT,
        parent=PARENT,
        cutoff=CUTOFF.isoformat(),
        seals={
            **frame.SEALS,
            "decisions_sha256": DECISIONS_SHA,
            "review_inventory_sha256": older_queue.INVENTORY_SHA256,
            "queue_sha256": seal,
        },
        catalog=len(catalog),
        games_without_parent_changes=sum(not game.starting for game in catalog.values()),
        previously_sampled_passages=sampled,
        received=counts.total(),
        dispositions=counts,
        total=_coverage(rows),
        by_genre={genre: _coverage([r for r in rows if r["genre"] == genre]) for genre in LABELS},
        topic=Counter(r["cues"]["topic"] for r in rows),
        comparison=Counter(r["cues"]["comparison"] for r in rows),
        timing=Counter(r["timing"] for r in rows),
        trigger=sum(r["cues"]["trigger"] for r in rows),
        repair=sum(r["cues"]["repair"] for r in rows),
        prefixes={
            str(n): {
                **_coverage(rows[:n]),
                "genres": Counter(r["genre"] for r in rows[:n]),
                "comparison": Counter(r["cues"]["comparison"] for r in rows[:n]),
            }
            for n in (50, 250, 1000)
            if len(rows) >= n
        },
    )


def _replay(row, game, plan, *, fragment=False):
    locator = row["locator"]
    n = locator["record"]
    page, checksum = _read(row["app"], plan, locator["page_sha256"])
    require(type(n) is int and 1 <= n <= len(page["records"]), "Missing record")
    raw = page["records"][n - 1]["text"]
    span = Span.model_validate(row["span"])
    pos = len(raw.encode()[: span.start].decode())
    text = row["passage"]
    cues = signal(text)
    require(
        release(game.title, raw.partition("\n")[0])
        and cues
        and (pos, text) in _eligible_windows(raw),
        "Ineligible passage",
    )
    current = _record(game, page, n, checksum, (pos, text, cues))
    current.update(rank=row["rank"], priority=row["priority"])
    require(canonical(current) == canonical(row), "Invalid announcement binding")
    source = Source.model_validate(current["source"])
    if fragment:
        return Fragment(
            source,
            span,
            text,
            "patch",
            cues["score"],
            game.title,
            raw.partition("\n")[0][:140],
            game.genre,
        )
    return source


def candidates():
    """Stream the authenticated private queue. Only replayed rows are ready for reading."""
    try:
        _private(QUEUE)
        archive = QUEUE.read_bytes()
        require(digest(archive) == QUEUE_SHA, "Changed announcement queue")
        for line in io.BytesIO(archive):
            yield json.loads(line, object_pairs_hook=no_duplicates)
    except (OSError, TypeError, ValueError):
        raise ValueError("Cannot authenticate announcement queue") from None


def verified_fragments(rows: list[dict]) -> list[Fragment]:
    """Reopen the exact bytes and prepare private fieldwork inputs. Never log these objects."""
    try:
        if type(rows) is not list or not rows:
            raise ValueError
        pending = {row["key"]: canonical(row) for row in rows}
        require(len(pending) == len(rows), "Repeated key")
        for item in candidates():
            if item["key"] in pending:
                require(pending.pop(item["key"]) == canonical(item), "Changed row")
                if not pending:
                    break
        require(not pending, "Unknown candidate")
        catalog, plans, _ = _inputs()
        return [
            _replay(r, catalog[r["app"]], plans[r["app"]]["patch"], fragment=True) for r in rows
        ]
    except (
        AttributeError,
        LookupError,
        OSError,
        OverflowError,
        RecursionError,
        TypeError,
        ValueError,
    ):
        raise ValueError("Announcement source verification failed") from None


def verify_sources(rows: list[dict]) -> list[Source]:
    """Check complete queue membership, catalog binding, eligibility and the original bytes."""
    return [item.source for item in verified_fragments(rows)]


def replay(row: dict) -> Source:
    """Check one candidate. Prefer verify_sources for a batch."""
    return verify_sources([row])[0]


def build(*, write=False, verify=False):
    """Reconstruct from sealed sources. Never replace an existing edition."""
    require(not (write and verify), "Choose write or verify")
    rows, counts, sampled, catalog = _draw()
    data = b"".join(canonical(row) + b"\n" for row in rows)
    seal = digest(data)
    summary = _summary(rows, counts, sampled, catalog, seal)
    if write or verify:
        require(seal == QUEUE_SHA, "Unexpected announcement selection")
        report = canonical(summary) + b"\n"
        for path in (QUEUE, PUBLIC):
            older_queue._check_target(path, private=path == QUEUE)
        if write:
            private_root(PRIVATE.parent)
            private_root(PRIVATE)
            same_or_new(QUEUE, data)
            same_or_new(PUBLIC, report)
        _private(QUEUE)
        require(file_hash(QUEUE) == seal and PUBLIC.read_bytes() == report, "Inventory mismatch")
    return summary


if __name__ == "__main__":
    os.umask(0o077)
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_mutually_exclusive_group()
    modes.add_argument("--write", action="store_true")
    modes.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    try:
        result = build(write=args.write, verify=args.verify)
    except (
        AttributeError,
        LookupError,
        OSError,
        OverflowError,
        RecursionError,
        TypeError,
        ValueError,
    ):
        cli.error("Historical announcement inventory failed verification")
    print(json.dumps(result, indent=2, sort_keys=True))
