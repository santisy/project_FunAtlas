"""Collect English Wikipedia gameplay sections using precise Steam app identifiers."""

import argparse
import json
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from itertools import batched
from pathlib import Path
from typing import Any
from urllib.parse import unquote

import httpx

from funatlas.studio.catalog import listings
from funatlas.studio.cohorts import Entry
from funatlas.studio.genres import Genre
from funatlas.studio.wiki import (
    CHANGES,
    CUTOFF,
    LICENSE_URL,
    WikiIdentity,
    WikiReference,
    attribution,
    history_url,
    identity_url,
    revision_url,
)

from . import wiki_context
from .wiki_api import QUERY, WIKIPEDIA, Wikimedia
from .wiki_sections import extract, gameplay_heading

PRIVATE = Path(".cache/v04/wiki")
PUBLIC = Path("eval/v04/wiki")
CASUAL = Path("eval/v04/casual/candidates.jsonl")
OUTCOMES = {
    *wiki_context.HOLD,
    "attributed",
    "ambiguous_app",
    "no_app_match",
    "no_english_article",
    "shared_item",
    "title_mismatch",
    "no_eligible_revision",
    "article_mismatch",
    "check_attribution",
    "ambiguous_section",
    "no_gameplay_section",
    "insufficient_prose",
}


@dataclass(frozen=True)
class Game:
    app: int
    name: str
    genre: Genre
    reviews: int | None = None


@dataclass(frozen=True)
class Match:
    qid: str
    revision: int
    title: str | None


def candidates(extension: Path) -> dict[int, Game]:
    games = {
        g.app: Game(g.app, g.title, "deckbuilder", g.reviews)
        for g in listings().values()
        if g.status == "released"
    }
    for line in extension.read_bytes().splitlines():
        entry = Entry.model_validate_json(line)
        row = entry.row
        if row.app in games:
            raise ValueError("Repeated game across cohorts")
        games[row.app] = Game(row.app, row.title, entry.genre, row.reviews)
    return games


def lookup(api: Wikimedia, apps: tuple[int, ...]) -> dict[int, set[Match]]:
    if not 1 <= len(apps) <= 120 or any(type(a) is not int or a < 1 for a in apps):
        raise ValueError("Expected a batch of Steam application IDs")
    values = " ".join(f'"{a}"' for a in apps)
    query = (
        "SELECT ?app ?item ?rev ?article WHERE { VALUES ?app { "
        + values
        + " } ?item wdt:P1733 ?app . OPTIONAL { ?item schema:version ?rev . } "
        "OPTIONAL { ?article schema:about ?item ; schema:isPartOf <https://en.wikipedia.org/> . } }"
    )
    results = api.get(QUERY, {"query": query}).payload["results"]["bindings"]
    matches: dict[int, set[Match]] = {app: set() for app in apps}
    for found in results:
        app = int(found["app"]["value"])
        qid = found["item"]["value"].removeprefix("http://www.wikidata.org/entity/")
        if not re.fullmatch(r"Q[1-9][0-9]*", qid) or app not in matches:
            raise ValueError("Unexpected Wikidata item or app")
        title = None
        if "article" in found:
            url = found["article"]["value"]
            if not url.startswith("https://en.wikipedia.org/wiki/"):
                raise ValueError("Unexpected article domain")
            title = unquote(url.split("/wiki/", 1)[1], errors="strict").replace("_", " ")
            if "|" in title or not title.strip():
                raise ValueError("Invalid article title")
        matches[app].add(Match(qid, int(found["rev"]["value"]), title))
    return matches


def stem(name: str) -> str:
    title = re.sub(r"\s*\((?:[12]\d{3} )?(?:video |computer )?game\)$", "", name, flags=re.I)
    title = unicodedata.normalize("NFD", title.replace("™", "").replace("®", ""))
    return "".join(c for c in title.casefold().replace("&", "and") if c.isalnum() or c == "+")


# These title differences were checked against the linked game pages. Exact
# P1733 and the page's reverse Wikidata link remain mandatory in every case.
ALIASES = {
    2593370: (
        "Q125636766",
        "The Hungry Lamb: Traveling in the Late Ming Dynasty",
        "The Hungry Lamb",
    ),
    1307580: ("Q110468743", "TOEM: A Photo Adventure", "Toem"),
    846470: ("Q43304591", "Moss VR", "Moss (video game)"),
    644390: ("Q112324775", "D&D Lords of Waterdeep", "Lords of Waterdeep (video game)"),
    2059670: ("Q113268967", "Moss II VR", "Moss: Book II"),
    599000: ("Q5436927", "Pizza Connection 2", "Fast Food Tycoon 2"),
    302180: ("Q2071785", "Voyage: Journey to the Moon", "Voyage: Inspired by Jules Verne"),
    211070: ("Q3636865", "Check vs Mate", "Battle vs. Chess"),
    575340: (
        "Q55381962",
        "Chessaria: The Tactical Adventure (Chess)",
        "Chessaria: The Tactical Adventure",
    ),
    1042380: ("Q106513192", "Hundred Days - Winemaking Simulator", "Hundred Days (video game)"),
    1298480: ("Q111107319", "Kardboard Kings: Card Shop Simulator", "Kardboard Kings"),
    617440: ("Q33101566", "Arcade Mayhem Juanito", "Juanito Arcade Mayhem"),
    4348910: ("Q140995152", "Probably Stolen - Cyberpunk Shopkeeper Sim", "Probably Stolen"),
    1210320: ("Q108816171", "Potion Craft: Alchemist Simulator", "Potion Craft"),
    770810: (
        "Q116120949",
        "Good Pizza, Great Pizza - Cozy Cooking Simulator",
        "Good Pizza, Great Pizza",
    ),
    977400: ("Q111271243", "Cell to Singularity - Evolution Never Ends", "Cell to Singularity"),
    238260: ("Q7757153", "Pinball Arcade", "The Pinball Arcade"),
    329110: ("Q78264804", "Gems of War - Puzzle RPG", "Gems of War"),
    810500: ("Q122377775", "PowerBeatsVR - VR Fitness", "PowerBeatsVR"),
    2868840: ("Q125419457", "Slay the Spire 2", "Slay the Spire II"),
    3784030: ("Q138411445", "RACCOIN: Coin Pusher Roguelike", "Raccoin"),
    3265700: (
        "Q136905137",
        "Vampire Crawlers: The Turbo Wildcard from Vampire Survivors",
        "Vampire Crawlers",
    ),
    3812600: ("Q137345930", "ReStory: Chill Electronics Repairs", "ReStory"),
    3552140: ("Q138818932", "Retro Rewind - Video Store Simulator", "Retro Rewind"),
}


def identify(api: Wikimedia, games: dict[int, Game], status: dict[int, str]) -> dict[int, Match]:
    links: dict[int, set[Match]] = {}
    for chunk in batched(games, 120):
        links.update(lookup(api, chunk))
    counts = Counter(m.qid for group in links.values() for m in group)
    verified = {}
    for app, group in links.items():
        if not group:
            status[app] = "no_app_match"
        elif len(group) > 1:
            status[app] = "ambiguous_app"
        else:
            match = next(iter(group))
            if not match.title:
                status[app] = "no_english_article"
            elif counts[match.qid] > 1:
                status[app] = "shared_item"
            elif (not stem(match.title) or stem(match.title) != stem(games[app].name)) and (
                ALIASES.get(app) != (match.qid, games[app].name, match.title)
            ):
                status[app] = "title_mismatch"
                print("Check title", app, games[app].name, match, flush=True)
            else:
                verified[app] = match
    return verified


@dataclass(frozen=True)
class Revision:
    pageid: int
    revid: int
    timestamp: datetime


def revisions(
    api: Wikimedia, links: dict[int, Match], status: dict[int, str]
) -> dict[int, Revision]:
    output = {}

    def pages(titles: list[str], *, older: bool = False) -> dict[str, dict[str, Any]]:
        params: dict[str, str | int] = {
            "action": "query",
            "prop": "pageprops|revisions",
            "titles": "|".join(titles),
            "ppprop": "wikibase_item|disambiguation",
            "rvprop": "ids|timestamp",
        }
        if older:
            params["rvstart"] = CUTOFF.strftime("%Y-%m-%dT%H:%M:%SZ")
            params["rvdir"] = "older"
            params["rvlimit"] = 1
        payload = api.get(WIKIPEDIA, params).payload["query"]
        result = {p["title"]: p for p in payload["pages"]}
        if set(result) != set(titles):
            raise ValueError("Missing or unexpected Wikipedia title")
        return result

    for batch in batched(links, 25):
        group = pages([str(links[a].title) for a in batch])
        for app in batch:
            match = links[app]
            title = str(match.title)
            page = group[title]
            if (
                page.get("revisions")
                and datetime.fromisoformat(page["revisions"][0]["timestamp"]) > CUTOFF
            ):
                page = pages([title], older=True)[title]
            props = page.get("pageprops", {})
            if not page.get("revisions"):
                status[app] = "no_eligible_revision"
            elif (
                page.get("ns") != 0
                or "disambiguation" in props
                or props.get("wikibase_item") != match.qid
            ):
                status[app] = "article_mismatch"
            else:
                rev = page["revisions"][0]
                stamp = datetime.fromisoformat(rev["timestamp"])
                if stamp > CUTOFF:
                    raise ValueError("Post-cutoff revision")
                output[app] = Revision(page["pageid"], rev["revid"], stamp)
    return output


def retrieve(api: Wikimedia, link: Match, rev: Revision) -> tuple[datetime, str]:
    result = api.get(
        WIKIPEDIA,
        {"action": "parse", "oldid": rev.revid, "prop": "text|revid", "disableeditsection": 1},
    )
    item = result.payload["parse"]
    if (
        item.get("revid") != rev.revid
        or item.get("pageid") != rev.pageid
        or item.get("title") != link.title
    ):
        raise ValueError("Parsed article differs from the verified revision")
    return result.fetched, item["text"]


def reference(
    game: Game, link: Match, rev: Revision, fetched: datetime, section: str, text: str
) -> WikiReference:
    body = text.encode()
    title = str(link.title)
    return WikiReference(
        app=game.app,
        game=game.name,
        genre=game.genre,
        qid=link.qid,
        pageid=rev.pageid,
        title=title,
        revision=rev.revid,
        timestamp=rev.timestamp,
        fetched=fetched,
        url=revision_url(rev.revid),
        history=history_url(rev.pageid),
        credit=attribution(title, rev.revid),
        license="CC-BY-SA-4.0",
        license_url=LICENSE_URL,
        changes=CHANGES,
        identity=WikiIdentity(
            method="P1733", revision=link.revision, url=identity_url(link.revision)
        ),
        section=section,
        sha256=sha256(body).hexdigest(),
        nbytes=len(body),
    )


def encode(row: dict[str, Any]) -> bytes:
    return (
        json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()


def private_row(ref: WikiReference, text: str) -> bytes:
    if not ref.resolves(text.encode()):
        raise ValueError("Passage digest or size changed")
    return encode({**ref.model_dump(mode="json"), "text": text})


def write(path: Path, content: bytes, *, private: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700 if private else 0o755)
    tmp = path.with_suffix(".tmp")
    with tmp.open("wb") as target:
        tmp.chmod(0o600 if private else 0o644)
        target.write(content)
    tmp.replace(path)


def volume(games: dict[int, Game], status: dict[int, str]) -> dict[str, dict[str, int]]:
    buckets: dict[str, dict[str, int]] = {}
    for app, game in games.items():
        value = game.reviews
        label = (
            "unknown"
            if value is None
            else ("0-24", "25-249", "250-2499", "2500+")[
                sum(value >= cutoff for cutoff in (25, 250, 2500))
            ]
        )
        group = buckets.setdefault(label, {"eligible": 0, "attributed": 0})
        group["eligible"] += 1
        group["attributed"] += int(status[app] == "attributed")
    return buckets


def report(games: dict[int, Game], status: dict[int, str], references: bytes) -> dict[str, Any]:
    if games.keys() != status.keys() or set(status.values()) - OUTCOMES:
        raise ValueError("Unaccounted applications")
    groups: dict[str, dict[str, list[int]]] = defaultdict(lambda: defaultdict(list))
    for app in sorted(games):
        groups[games[app].genre][status[app]].append(app)
    return {
        "cutoff": CUTOFF.isoformat(),
        "catalog_sha256": sha256(
            b"".join(
                encode({"app": g.app, "title": g.name, "genre": g.genre, "reviews": g.reviews})
                for g in sorted(games.values(), key=lambda x: x.app)
            )
        ).hexdigest(),
        "references_sha256": sha256(references).hexdigest(),
        "context_sha256": sha256(wiki_context.RECEIPTS.read_bytes()).hexdigest(),
        "total": len(games),
        "review_volume": volume(games, status),
        "counts": dict(Counter(status.values())),
        "genres": {
            key: {state: len(apps) for state, apps in by_state.items()}
            for key, by_state in groups.items()
        },
        "applications": groups,
    }


def review_context(api: Wikimedia, games: dict[int, Game], private: Path) -> None:
    """Produce a draft of the identity ledger without publishing or touching the import."""
    status: dict[int, str] = {}
    links = identify(api, games, status)
    pending = revisions(api, links, status)
    prior = wiki_context.receipts()
    store = wiki_context.metadata(private / "valve", list(pending), live=api.live)
    rows = []
    for app, rev in pending.items():
        _, html = retrieve(api, links[app], rev)
        _, text = extract(html, rev.revid)
        rows.append(
            wiki_context.proposal(
                app=app,
                game=games[app].name,
                qid=links[app].qid,
                revision=rev.revid,
                html=html,
                has_passage=bool(text),
                store=store[app],
                prior=prior.get(app),
            )
        )
    write(private / "context-proposed.jsonl", b"".join(map(encode, rows)), private=True)
    print(dict(Counter(r["outcome"] for r in rows)))


def acquire(api: Wikimedia, games: dict[int, Game], private: Path, public: Path) -> dict[str, Any]:
    status: dict[int, str] = {}
    links = identify(api, games, status)
    pending = revisions(api, links, status)
    contexts = wiki_context.receipts()
    print(f"Checking {len(pending)} revisions across {len(games)} games", flush=True)
    private_data = bytearray()
    public_data = bytearray()
    for index, (app, rev) in enumerate(pending.items(), 1):
        fetched, html = retrieve(api, links[app], rev)
        section, text = extract(html, rev.revid)
        if text:
            check = wiki_context.outcome(
                contexts.get(app), games[app].name, links[app].qid, rev.revid, html
            )
            if check != "attributed":
                status[app] = check
                print("Hold", app, games[app].name, check, flush=True)
                continue
            ref = reference(games[app], links[app], rev, fetched, section, text)
            private_data.extend(private_row(ref, text))
            public_data.extend(encode(ref.model_dump(mode="json")))
            status[app] = "attributed"
        else:
            status[app] = section
            print("Hold", app, games[app].name, section, flush=True)
        if index % 20 == 0:
            print(f"Checked {index}/{len(pending)}", flush=True)
    if not private_data:
        raise ValueError("No gameplay passages passed screening")
    ledger = report(games, status, bytes(public_data))
    write(private / "import.jsonl", bytes(private_data), private=True)
    write(public / "references.jsonl", bytes(public_data))
    write(public / "coverage.json", (json.dumps(ledger, indent=2, sort_keys=True) + "\n").encode())
    return ledger


def verify(games: dict[int, Game], public: Path) -> dict[str, Any]:
    """Validate published attribution and denominator without any private responses."""
    ledger: dict[str, Any] = json.loads((public / "coverage.json").read_bytes())
    references = (public / "references.jsonl").read_bytes()
    status: dict[int, str] = {}
    for genre, states in ledger["applications"].items():
        for state, ids in states.items():
            for app in ids:
                if (
                    type(app) is not int
                    or app in status
                    or app not in games
                    or games[app].genre != genre
                ):
                    raise ValueError("Repeated application or incorrect genre")
                status[app] = state
    if ledger != report(games, status, references):
        raise ValueError("Inconsistent coverage or reference digest")
    pending = {a for a, state in status.items() if state == "attributed"}
    contexts = wiki_context.receipts()
    seen_pages: set[int] = set()
    seen_items: set[str] = set()
    for row in references.splitlines():
        ref = WikiReference.model_validate_json(row)
        game = games[ref.app]
        context = contexts.get(ref.app)
        if (
            not context
            or context["outcome"] not in wiki_context.ACCEPT
            or (ref.qid, ref.revision, ref.game)
            != (context["qid"], context["revision"], context["game"])
            or ref.app not in pending
            or ref.pageid in seen_pages
            or ref.qid in seen_items
            or game.name != ref.game
            or game.genre != ref.genre
            or (
                stem(ref.game) != stem(ref.title)
                and ALIASES.get(ref.app) != (ref.qid, ref.game, ref.title)
            )
            or not gameplay_heading(ref.section, ref.revision)
        ):
            raise ValueError("Duplicated or misbound reference")
        pending.remove(ref.app)
        seen_pages.add(ref.pageid)
        seen_items.add(ref.qid)
    if pending or not seen_pages:
        raise ValueError("Missing article attribution")
    return ledger


def replay(api: Wikimedia, private: Path, public: Path) -> None:
    """Recreate the accepted passages from pinned article IDs, skipping discovery."""
    output = bytearray()
    for row in (public / "references.jsonl").read_bytes().splitlines():
        ref = WikiReference.model_validate_json(row)
        link = Match(ref.qid, ref.identity.revision, ref.title)
        rev = Revision(ref.pageid, ref.revision, ref.timestamp)
        _, html = retrieve(api, link, rev)
        section, passage = extract(html, rev.revid)
        if section != ref.section or not ref.resolves(passage.encode()):
            raise ValueError(f"Content changed for app {ref.app}, article revision {ref.revision}")
        output.extend(private_row(ref, passage))
    if not output:
        raise ValueError("No accepted revisions to replay")
    write(private / "import.jsonl", bytes(output), private=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--extension", type=Path, default=CASUAL)
    parser.add_argument("--public", type=Path, default=PUBLIC)
    parser.add_argument("--private", type=Path, default=PRIVATE)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verify", action="store_true", help="Check published metadata offline.")
    mode.add_argument(
        "--review-context",
        action="store_true",
        help="Draft a private context ledger from Wikimedia and Steam metadata.",
    )
    mode.add_argument("--replay", action="store_true", help="Read the pinned article revisions.")
    parser.add_argument("--live", action="store_true", help="Fetch missing private responses.")
    args = parser.parse_args()
    if args.verify and args.live:
        parser.error("--verify is offline")
    games = candidates(args.extension)
    if not args.verify:
        with httpx.Client(timeout=45) as client:
            api = Wikimedia(args.private / "http", client, live=args.live)
            if args.review_context:
                review_context(api, games, args.private)
                return
            if args.replay:
                verify(games, args.public)
                replay(api, args.private, args.public)
            else:
                acquire(api, games, args.private, args.public)
            print(f"{api.requests} HTTP requests, {api.reused} responses reused")
    ledger = verify(games, args.public)
    print(json.dumps(ledger["counts"], sort_keys=True))


if __name__ == "__main__":
    main()
