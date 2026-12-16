"""Pair itch.io project discussions with the publisher's Steam AppID, including demos."""

import re
import unicodedata
from html import unescape
from html.parser import HTMLParser

from .community_http import Capture

# Only browse public tag pages, never search endpoints or profile pages.
SECTIONS = (
    ("tag-deck-building/tag-roguelike", 20),
    ("top-rated/tag-deck-building", 8),
    ("tag-deck-building/tag-roguelite", 12),
    ("genre-strategy/tag-deck-building", 8),
    ("tag-card-game/tag-roguelike", 10),
)
PROJECT = re.compile(r"https://([a-z0-9-]+)\.itch\.io/([a-z0-9-]+)")
STEAM = re.compile(r"https?://store\.steampowered\.com/(?:app|widget)/([1-9]\d*)(?:[/?#]|$)")
PREVIEW = re.compile(r"\b(?:classic|alpha|beta|demo|origins|prototype|preview|lite)\b", re.I)


def slug(value: str) -> str:
    return re.sub("[^a-z0-9]", "", unicodedata.normalize("NFKD", value).casefold())


def candidates(body: bytes, names: dict[int, str]) -> dict:
    links = {}
    for match in re.finditer(
        r'class="game_title"><a [^>]*href="([^"]+)"[^>]*>([^<]+)</a>', body.decode()
    ):
        url, title = match.groups()
        project = PROJECT.fullmatch(url)
        if not project:
            continue
        name = slug(unescape(title))
        path = slug(project[2])
        apps = [
            app
            for app, key in names.items()
            if len(key) >= 4 and (key in (name, path) or (len(key) >= 6 and name.startswith(key)))
        ]
        if apps:
            links[url] = apps
    return {"links": links}


class Project(HTMLParser):
    """Read semantic fields only. Do not retain page HTML, authors or media."""

    def __init__(self, url: str) -> None:
        super().__init__()
        project = PROJECT.fullmatch(url)
        if not project:
            raise ValueError("Unexpected project URL")
        self.url = url
        self.publisher = "https://itch.io/profile/" + project[1]
        self.apps: set[int] = set()
        self.before: int | None = None
        self.received = self.depth = 0
        self.description = self.body = self.post = -1
        self.heading = self.byline = self.dated = False
        self.title = self.thread = ""
        self.posts: list[dict] = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = (attrs.get("class") or "").split()
        href = attrs.get("href") or ""
        if tag == "div":
            self.depth += 1
            if "formatted_description" in classes and self.post < 0:
                self.description = self.depth
            if "community_post" in classes:
                self.received += 1
                self.post = self.depth
                self.parts: list[str] = []
                self.id = (attrs.get("id") or "").removeprefix("post-")
                self.skip = bool({"disabled", "is_deleted", "is_suspended"}.intersection(classes))
                self.linked = False
                self.date = None
                if "is_reply" not in classes:
                    self.thread = self.id
            if self.post > 0 and "post_body" in classes:
                self.body = self.depth
        elif tag == "h1":
            self.heading = True
        elif self.post > 0 and tag == "span":
            if "post_date" in classes:
                self.date = (attrs.get("title") or "")[:10]
                self.dated = True
            if "post_author" in classes:
                self.byline = True
        elif self.post > 0 and tag == "a":
            if self.byline and href == self.publisher:
                self.skip = True
            if self.dated and href == "https://itch.io/post/" + self.id:
                self.linked = True
        elif self.post < 0 and tag == "a" and "page_link" in classes:
            prefix = self.url + "/comments?before="
            if href.startswith(prefix) and href[len(prefix) :].isdigit():
                self.before = int(href[len(prefix) :])
        if self.description > 0 and self.post < 0 and tag in ("a", "button", "iframe"):
            target = {"a": "href", "button": "title", "iframe": "src"}[tag]
            if match := STEAM.match(attrs.get(target) or ""):
                self.apps.add(int(match[1]))
        if self.body > 0 and tag in ("p", "li", "br", "img"):
            self.parts.append(" ")
        if self.body > 0 and tag in ("blockquote", "script", "code", "a", "style"):
            self.skip = True

    def handle_data(self, data):
        if self.body > 0:
            self.parts.append(data)
        if self.heading:
            self.title += data

    def handle_endtag(self, tag):
        if tag == "h1":
            self.heading = False
        if tag == "span":
            self.byline = self.dated = False
        if tag != "div":
            return
        if self.depth == self.description:
            self.description = -1
        if self.depth == self.body:
            self.body = -1
        if self.depth == self.post:
            if self.linked and self.thread.isdecimal() and self.id.isdecimal() and not self.skip:
                self.posts.append(
                    dict(id=self.id, date=self.date, thread=self.thread, text="".join(self.parts))
                )
            self.post = -1
        self.depth -= 1

    def read(self, body: bytes) -> dict:
        self.feed(body.decode())
        self.close()
        return dict(
            apps=sorted(self.apps),
            before=self.before,
            posts=self.posts,
            received=self.received,
            preview=bool(PREVIEW.search(self.title)),
        )


def collect(
    capture: Capture,
    catalog: dict[int, str],
    pages: int,
    *,
    sections: tuple[tuple[str, int], ...] | None = None,
) -> list[dict]:
    names = {app: slug(title) for app, title in catalog.items()}
    seen = set()
    output = []
    for section, stop in SECTIONS if sections is None else sections:
        for n in range(1, stop + 1):
            index = "https://itch.io/games/" + section + (f"?page={n}" if n > 1 else "")
            listing = capture.page(index, lambda body: candidates(body, names))
            if not listing or listing["status"] != 200:
                break
            capture.metrics["tag_pages"] += 1
            for url, apps in sorted(listing["links"].items()):
                if url in seen or not PROJECT.fullmatch(url):
                    continue
                seen.add(url)
                data = capture.page(url, Project(url).read)
                if not data or data["status"] != 200:
                    continue
                capture.metrics["project_pages"] += 1
                match = set(apps).intersection(data["apps"])
                if len(match) != 1:
                    continue
                capture.metrics["confirmed_projects"] += 1
                app = match.pop()
                build = "demo_or_prototype" if data["preview"] else "unverified"
                cursors = set()
                for page in range(1, pages + 1):
                    if not data or data["status"] != 200:
                        break
                    capture.metrics["confirmed_pages"] += 1
                    capture.metrics["post_blocks"] += data["received"]
                    output.extend(
                        dict(
                            **p,
                            app=app,
                            source="itch",
                            fetched=data["fetched"],
                            project_version=build,
                        )
                        for p in data["posts"]
                    )
                    if capture.client:
                        print("itch", app, page, data["received"], len(data["posts"]), flush=True)
                    cursor = data.get("before")
                    if page == pages or not cursor or cursor in cursors:
                        break
                    cursors.add(cursor)
                    nxt = url + "/comments?before=" + str(int(cursor))
                    data = capture.page(nxt, Project(url).read)
    return output
