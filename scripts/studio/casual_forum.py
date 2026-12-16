"""Bounded discovery of public itch.io game discussions for the five new Steam groups."""

import argparse
import fcntl
import json
import math
import os
import re
from collections import Counter, defaultdict
from contextlib import redirect_stdout
from datetime import UTC, datetime
from hashlib import sha256
from html import unescape
from html.parser import HTMLParser
from itertools import zip_longest
from pathlib import Path

import httpx

from . import community
from . import community_itch as itch
from .community_http import AGENT, Capture, encode, origin, private_dir, write

ROOT = Path(".cache/v04/casual-forum")
TABLES = Path("eval/v04/casual")
CANDIDATES = TABLES / "candidates.jsonl"
DEPTH = TABLES / "catalog.jsonl"
PREVIOUS = Path(".cache/v04/community/inputs.jsonl")
EXPECTED = {
    CANDIDATES: "0e52eef4abe4648b0b67a85375b8e4a2c9e7064d0f57b06dde98e078d810404c",
    DEPTH: "acaddc73bf22504cf027ef84654c0a2669e840acc047c2f8d96cacb9e94a1367",
    PREVIOUS: "e780a1e2277e749d9ba95991edc222021263a8c4c6a2d455d214c1657886bdca",
}
CUTOFF = datetime(2026, 12, 15, tzinfo=UTC)
TERMS = "https://itch.io/docs/legal/terms"
POLICY = "b68c4787fc9c6ea9afa0d008220827e293173b08345bf26e758a0c47f1090586"
LIMIT = 1490  # Ten requests held out for the initial policy review.
DELAY = 5
PROJECTS = 400
PAGES = 5
TAGS = {
    "puzzle": ("genre-puzzle", "top-rated/genre-puzzle", "tag-sokoban", "tag-match-3", "tag-logic"),
    "management": (
        "tag-management",
        "top-rated/tag-management",
        "tag-tycoon",
        "tag-resource-management",
        "tag-time-management",
    ),
    "idle": (
        "tag-idle",
        "top-rated/tag-idle",
        "tag-clicker",
        "top-rated/tag-clicker",
        "tag-incremental",
    ),
    "arcade": (
        "tag-arcade",
        "top-rated/tag-arcade",
        "genre-rhythm",
        "tag-bullet-hell",
        "tag-pinball",
    ),
    "tabletop": (
        "tag-board-game",
        "top-rated/tag-board-game",
        "tag-dice",
        "genre-card-game",
        "tag-solitaire",
    ),
}
SECTIONS = tuple((tags[i], 20) for i in range(5) for tags in TAGS.values())
LISTINGS = {
    "https://itch.io/games/" + section + (f"?page={page}" if page > 1 else ""): genre
    for genre, tags in TAGS.items()
    for section in tags
    for page in range(1, 21)
}
TITLE = re.compile(r'class="game_title"><a [^>]*href="([^"]+)"[^>]*>([^<]+)</a>')
RESERVED = {"search", "profile", "login", "embed", "checkout", "download", "api"}
SUFFIX = re.compile(
    r"[\s:–—|(/\[\-]+(?:(?:free|playable|public) )?(?:demo|prototype|alpha|beta|preview|lite|trial|early access)(?: version)?[)\]]?\s*$",
    re.I,
)
# The source parser already rejects profile links, quotes and many forms of disclosure.
PERSONAL = re.compile(
    r"\b(?:my (?:friend|partner|parent|sibling|family|email|name|age|address|town|city|country|teacher|student|workplace|phone|son|daughter)"
    r"|i (?:grew up|go to school|am studying|work (?:in|as|at)|moved|suffer|was diagnosed)|[0-9]+ years? old|\w+\.\w+@|linktr\.ee|pronouns)\b",
    re.I,
)
# A second, deliberately conservative privacy check on the final private handoff.
QUARANTINE = re.compile(
    r"\b(?:my (?:boyfriend|girlfriend|cousin|nephew|niece|children|aunt|uncle|neighbou?r"
    r"|step(?:mother|father)|grand(?:mother|father|ma|pa)|colleague|siblings?|employer|students?"
    r"|birthday|real name|disability)|i['’]?m (?:from|based|living)"
    r"|i (?:study|live|work|grew up) (?:near|at|in|for)|(?:my|an?) (?:e-?mail|telephone|address)"
    r"|phone number|[0-9]+[- ]?years?[- ]?old|medical|illness|suffer from|hospitalized"
    r"|patreon|mastodon|tumblr|bluesky|tiktok|snapchat|linkedin|ko-fi|substack)\b",
    re.I,
)


def records(path):
    data = path.read_bytes()
    if sha256(data).hexdigest() != EXPECTED[path]:
        raise ValueError("Changed catalog or duplicate reference")
    return [json.loads(line) for line in data.splitlines()]


def catalog():
    rows = records(CANDIDATES)
    names = {r["row"]["app"]: r["row"]["title"] for r in rows}
    groups = {r["row"]["app"]: r["genre"] for r in rows}
    depth = {r["row"]["app"] for r in records(DEPTH)}
    if len(names) != len(rows) or set(groups.values()) != set(TAGS) or not depth <= names.keys():
        raise ValueError("Changed candidate identifiers")
    return names, groups, depth


class Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def verify_terms(body):
    parsed = Text()
    parsed.feed(body.decode())
    parsed.close()
    content = " ".join(" ".join(parsed.parts).split())
    a = content.rfind("3. Acceptable Use")
    b = content.find("6. Digital Millennium Copyright Act", a)
    if a < 0 or b <= a or sha256(content[a:b].encode()).hexdigest() != POLICY:
        raise PermissionError("Review the changed public terms before any further capture")


def title_match(title, key):
    return len(key) >= 4 and key in (itch.slug(title), itch.slug(SUFFIX.sub("", title)))


def listing(body, names, options):
    """Require the displayed title to agree. A slug or a shared prefix alone is insufficient."""
    links = {}
    demos = []
    for url, raw in TITLE.findall(body.decode()):
        if url not in options or url.rsplit("/", 1)[-1] in RESERVED:
            continue
        title = unescape(raw)
        exact = [a for a in options[url] if title_match(title, names[a])]
        if len(exact) == 1:
            links[url] = exact
            if SUFFIX.search(title) or itch.PREVIEW.search(title):
                demos.append(url)
    return {"links": links, "demos": demos, "empty": b'class="game_title"' not in body}


class GamePage(itch.Project):
    """Retain an explicit build caveat, never description prose or account data."""

    mentions_preview = False

    def handle_data(self, data):
        if self.description > 0 and self.post < 0 and itch.PREVIEW.search(data):
            self.mentions_preview = True
        super().handle_data(data)


def protected(post):
    return sha256(("itch/" + post).encode()).hexdigest()


def screen(data, app):
    """Apply the full original filter before any discussion text reaches disk."""
    outcomes = Counter()
    kept = []
    blocked = []
    build = "demo_or_prototype" if data["preview"] else "unverified"
    for post in data["posts"]:
        row = dict(
            **post, app=app, source="itch", project_version=build, fetched=CUTOFF.isoformat()
        )
        reason, item = community.normalize(row)
        if item:
            text = item["text"]
            letters = [c for c in text if c.isalpha()]
            if item["date"] >= CUTOFF.date().isoformat():
                reason = "outside_snapshot"
            elif PERSONAL.search(text):
                reason = "privacy_or_noise"
            elif not letters or sum(c.isascii() for c in letters) < 0.90 * len(letters):
                reason = "language"
            else:
                kept.append(dict(post, text=text))
        if reason != "kept":
            # An unsafe edit invalidates an older duplicate without retaining the edited text.
            blocked.append(protected(post["id"]))
        outcomes[reason] += 1
    return {**data, "posts": kept, "blocked": blocked, "screen": outcomes}


def project_page(body, url, app, title, preview, *, continuation=False):
    page = GamePage(url)
    data = page.read(body)
    path = url.rsplit("/", 1)[-1].replace("-", " ")
    heading = page.title.strip()
    if not continuation and data["apps"] != [app]:
        return {"apps": [], "reason": "steam_link"}
    if continuation and data["apps"] not in ([], [app]):
        return {"apps": [], "posts": [], "received": 0, "reason": "other_product"}
    if not continuation and not title_match(heading or path, title):
        return {"apps": [], "reason": "heading"}
    data["preview"] = bool(
        preview
        or data["preview"]
        or page.mentions_preview
        or SUFFIX.search(path)
        or SUFFIX.search(heading)
    )
    data["identity"] = "continuation" if continuation else "heading" if heading else "path"
    return screen(data, app)


def balanced(projects, groups, limit):
    """Interleave distinct titles per group, preferring one project per title first."""
    first, extra = defaultdict(list), defaultdict(list)
    seen = set()
    for url in sorted(projects, key=lambda u: sha256(("casual04/" + u).encode()).digest()):
        app = projects[url]
        (extra if app in seen else first)[groups[app]].append(url)
        seen.add(app)
    ordered = []
    for pool in (first, extra):
        ordered.extend(u for batch in zip_longest(*(pool[g] for g in TAGS)) for u in batch if u)
    return {u: projects[u] for u in ordered[:limit]}


class Session(Capture):
    """One sequential client with a cumulative request ledger, including robots checks."""

    def __init__(self, root, names, groups, *, client=None, limit=LIMIT):
        private_dir(root)
        self.budget = root / "requests.json"
        self.stop = root / "stop.json"
        self.requests = (
            Counter(json.loads(self.budget.read_bytes())) if self.budget.exists() else Counter()
        )
        if (
            any(type(n) is not int or n <= 0 for n in self.requests.values())
            or self.requests.total() > LIMIT
        ):
            raise ValueError("Invalid request ledger")
        if client and self.stop.exists():
            raise PermissionError("Capture stopped. Review the access response before continuing.")
        super().__init__(
            root / "pages", client=client, limit=min(limit, LIMIT - self.requests.total())
        )
        self.names = {a: itch.slug(t) for a, t in names.items()}
        self.groups = groups
        self.scanning = True
        self.claims = defaultdict(set)
        self.demos = set()
        self.selection = {}
        self.confirmed = {}
        self.blocked = set()
        self.tags = Counter()
        self.checks = Counter()
        self.screen = Counter()

    def _defer(self, seconds):
        super()._defer(max(DELAY, seconds))

    def _allowed(self, url):
        try:
            seconds = super()._allowed(url)
        except PermissionError:
            write(self.stop, encode({"kind": "robots", "status": "disallowed"}))
            raise
        rate = self.rules[origin(url)].request_rate(AGENT)
        if rate:
            seconds = max(seconds, math.ceil(rate.seconds / max(rate.requests, 1)))
            self._defer(seconds)
        return max(DELAY, seconds)

    def _read(self, url, delay):
        if self.left <= 0:
            raise StopIteration
        kind = (
            "robots"
            if url.endswith("/robots.txt")
            else "terms"
            if url == TERMS
            else "tags"
            if url in LISTINGS
            else "comments"
            if "?before=" in url
            else "projects"
        )
        self.requests[kind] += 1
        write(self.budget, encode(self.requests))
        try:
            body = super()._read(url, max(delay, DELAY))
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            if status not in {301, 302, 404, 410} or kind in {"robots", "terms"}:
                write(self.stop, encode({"kind": kind, "status": status}))
            raise
        if (kind == "robots" and not re.search(rb"(?im)^\s*user-agent\s*:", body)) or (
            kind != "robots"
            and re.search(
                rb"(?i)<title>\s*(?:just a moment|access denied|attention required|verify you are human)",
                body,
            )
        ):
            write(self.stop, encode({"kind": kind, "status": "access_check"}))
            raise PermissionError("Unexpected access response")
        return body

    def review_access(self):
        verify_terms(self._read(TERMS, self._allowed(TERMS)))

    def page(self, url, parse):
        if url in LISTINGS:
            data = super().page(url, lambda raw: listing(raw, self.names, parse(raw)["links"]))
            if not data or data["status"] != 200:
                return data
            if data["empty"]:
                return None
            if self.scanning:
                self.tags[LISTINGS[url]] += 1
                for key, apps in data["links"].items():
                    self.claims[key].update(apps)
                self.demos.update(data["demos"])
                return dict(data, links={})
            return dict(
                data, links={u: [self.selection[u]] for u in data["links"] if u in self.selection}
            )

        project, _, cursor = url.partition("/comments?before=")
        if (
            project not in self.selection
            or not itch.PROJECT.fullmatch(project)
            or (project != url and (not cursor.isdecimal() or project not in self.confirmed))
        ):
            raise ValueError("Outside the reviewed public tag and project routes")
        app = self.selection[project]
        page = super().page(
            url,
            lambda raw: project_page(
                raw, project, app, self.names[app], project in self.demos, continuation=bool(cursor)
            ),
        )
        if page and page["status"] == 200:
            if not cursor and page["apps"] == [app]:
                self.confirmed[project] = app
            if "identity" in page:
                self.checks[page["identity"]] += 1
            else:
                self.checks["rejected_" + page["reason"]] += 1
            self.blocked.update(page.get("blocked", []))
            self.screen.update(page.get("screen", {}))
        return page

    def discover(self, names):
        itch.collect(self, names, 1, sections=SECTIONS)
        unique = {u: next(iter(ids)) for u, ids in self.claims.items() if len(ids) == 1}
        self.selection = balanced(unique, self.groups, PROJECTS)
        self.scanning = False

    def read_projects(self, names, depth):
        self.metrics.clear()
        self.checks.clear()
        self.screen.clear()
        self.confirmed.clear()
        self.blocked.clear()
        return itch.collect(self, names, depth, sections=SECTIONS)


def capture(root, names, groups, limit):
    private_dir(root)
    with (
        (root / ".capture.lock").open("a") as lock,
        httpx.Client(timeout=25, trust_env=False, follow_redirects=False) as client,
    ):
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        session = Session(root, names, groups, client=client, limit=limit)
        try:
            session.review_access()
            session.discover(names)
            print("Selected", len(session.selection), "project candidates", flush=True)
            for depth in range(1, PAGES + 1):
                with open(os.devnull, "w") as silent, redirect_stdout(silent):
                    session.read_projects(names, depth)
                print(
                    "Depth",
                    depth,
                    "confirmed",
                    len(session.confirmed),
                    "requests",
                    session.requests.total(),
                    flush=True,
                )
        except StopIteration:
            print("Request budget reached.", flush=True)


def signature(text):
    return re.sub(r"[\W_]+", "", text.casefold())


def filtered(rows, blocked, previous):
    candidates, tally = community.shortlist(rows)
    existing = {r["url"] for r in previous}
    copies = {signature(r["text"]) for r in previous}
    threads = Counter(r["thread"] for r in previous)
    used = {r["app"] for r in previous}
    kept = []
    excluded = Counter()
    for row in candidates:
        if protected(row["id"]) in blocked:
            excluded["excluded_edit"] += 1
        elif QUARANTINE.search(row["text"]):
            excluded["additional_privacy"] += 1
        elif row["url"] in existing:
            excluded["existing_locator"] += 1
        elif signature(row["text"]) in copies:
            excluded["existing_text"] += 1
        elif row["app"] in used:
            excluded["existing_app"] += 1
        elif threads[row["thread"]] >= 2:
            excluded["thread_cap"] += 1
        else:
            threads[row["thread"]] += 1
            kept.append(row)
    return kept, tally, excluded


def check_inputs(kept, previous, session):
    """Check the output contract against the catalog, confirmed roots and older inputs."""
    previous_apps = {r["app"] for r in previous}
    confirmed = set(session.confirmed.values())
    locators = {r["url"] for r in previous}
    copies = {signature(r["text"]) for r in previous}
    threads = Counter(r["thread"] for r in previous)
    for row in kept:
        url, post, text = row["url"], row["id"], row["text"]
        key = signature(text)
        if (
            row["app"] in previous_apps
            or row["app"] not in session.groups
            or row["app"] not in confirmed
            or row["source"] != "itch"
            or row["language"] != "english"
            or row["project_version"] not in {"demo_or_prototype", "unverified"}
            or row["date"] >= CUTOFF.date().isoformat()
            or protected(post) in session.blocked
            or QUARANTINE.search(text)
            or url != "https://itch.io/post/" + post
            or not re.fullmatch("itch-[1-9][0-9]{0,18}", row["thread"])
        ):
            raise ValueError("Out-of-scope post")
        if url in locators or key in copies or threads[row["thread"]] >= 2:
            raise ValueError("Repeated observation or overrepresented thread")
        locators.add(url)
        copies.add(key)
        threads[row["thread"]] += 1


def stage(root, names, groups, depth):
    """Offline replay only. Return aggregate counts and the private artifact hash."""
    session = Session(root, names, groups)
    session.discover(names)
    rows = session.read_projects(names, PAGES)
    previous = records(PREVIOUS)
    kept, tally, excluded = filtered(rows, session.blocked, previous)
    check_inputs(kept, previous, session)
    summary = {}
    for genre in TAGS:
        apps = {a for a, g in groups.items() if g == genre}
        matching = [r for r in kept if r["app"] in apps]
        seen = {r["app"] for r in matching}
        summary[genre] = dict(
            catalog=len(apps),
            depth_sample=len(apps & depth),
            tag_pages=session.tags[genre],
            selected_projects=sum(a in apps for a in session.selection.values()),
            selected_titles=len(apps.intersection(session.selection.values())),
            confirmed_titles=len(apps.intersection(session.confirmed.values())),
            titles=len(seen),
            depth_titles=len(seen & depth),
            inputs=len(matching),
            builds=Counter(r["project_version"] for r in matching),
        )
    data = b"".join(encode(r) for r in kept)
    result = dict(
        cutoff=CUTOFF.isoformat(),
        terms_sha256=POLICY,
        sections_sha256=sha256(encode(SECTIONS)).hexdigest(),
        catalog_sha256=EXPECTED[CANDIDATES],
        depth_sha256=EXPECTED[DEPTH],
        previous_inputs=len(previous),
        previous_inputs_sha256=EXPECTED[PREVIOUS],
        candidate_projects=len(session.claims),
        candidate_titles=len({a for ids in session.claims.values() for a in ids}),
        selected_projects_sha256=sha256(encode(session.selection)).hexdigest(),
        selected_projects=len(session.selection),
        excluded_ambiguous_projects=sum(len(ids) > 1 for ids in session.claims.values()),
        confirmed_titles=len(set(session.confirmed.values())),
        inputs_sha256=sha256(data).hexdigest(),
        inputs=len(kept),
        first_post=min((r["date"] for r in kept), default=None),
        last_post=max((r["date"] for r in kept), default=None),
        titles=len({r["app"] for r in kept}),
        depth_titles=len({r["app"] for r in kept} & depth),
        builds=Counter(r["project_version"] for r in kept),
        threads=len({r["thread"] for r in kept}),
        acquisition_limit=LIMIT,
        requests=session.requests,
        total_requests=session.requests.total(),
        stopped=session.stop.exists(),
        pages=session.metrics,
        identities=session.checks,
        screening=session.screen,
        shortlist=tally,
        excluded=excluded,
        groups=summary,
    )
    write(root / "inputs.jsonl", data)
    write(root / "summary.json", encode(result))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--limit", type=int, default=LIMIT)
    args = parser.parse_args()
    if not 1 <= args.limit <= LIMIT:
        parser.error("Outside request budget")
    os.umask(0o077)
    names, groups, depth = catalog()
    if args.live:
        capture(ROOT, names, groups, args.limit)
    else:
        print(json.dumps(stage(ROOT, names, groups, depth), indent=2))


if __name__ == "__main__":
    main()
