"""Extract article prose without navigation, captions, citations or competing sections."""

import re
import unicodedata
from html.parser import HTMLParser

HEADINGS = {
    "gameplay",
    "game play",
    "game mechanics",
    "rules",
    "gameplay and premise",
    "premise and gameplay",
    "story and gameplay",
    "gameplay and story",
    "gameplay and plot",
    "plot and gameplay",
    "gameplay and mechanics",
}
# Some mechanics use a narrower heading or an explicit game overview.
# Each exception was inspected and is bound to its one English Wikipedia revision.
REVIEWED = {1374682243: "Overview", 1360864335: "Card system"}


def gameplay_heading(value: str, revision: int | None) -> bool:
    return value.casefold() in HEADINGS or (
        revision is not None and REVIEWED.get(revision) == value
    )


SKIP = {
    "aside",
    "blockquote",
    "button",
    "caption",
    "cite",
    "code",
    "figure",
    "footer",
    "form",
    "header",
    "math",
    "nav",
    "noscript",
    "ol",
    "pre",
    "script",
    "style",
    "sup",
    "svg",
    "table",
    "ul",
}
VOID = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "source",
    "track",
    "wbr",
}
SIDE = re.compile(r"\b(plot|story|reception|development|characters|music|release|setting)\b", re.I)
# This selects possible mechanics for downstream checking. It cannot verify a rule.
CUE = re.compile(
    r"\b(?:players?|cards?|points?|score|scoring|items?|tokens?|levels?|puzzles?|turns?|"
    r"moves?|matches|board|combos?|enemies|rounds?|stages?|resources?|coins?|rewards?|"
    r"upgrades?|objectives?|time limit|controls?|progress|abilities|bonuses|tiles?|wins?)\b",
    re.I,
)
UNSAFE = re.compile(
    r"https?://|\b(?:citation needed|clarification needed|original research)\b|"
    r"[<>\u200b-\u200f\u202a-\u202e\u2066-\u2069]|"
    r"\b(?:ignore previous|system prompt|developer instruction|prompt injection)\b",
    re.I,
)


class Article(HTMLParser):
    def __init__(self, revision: int | None) -> None:
        super().__init__()
        self.revision = revision
        self.hidden: list[str] = []
        self.capture = ""
        self.fragments: list[str] = []
        self.root = 0
        self.excluded = 0
        self.sections: list[tuple[str, list[str]]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in VOID:
            if tag == "br" and not self.hidden:
                self.fragments.append(" ")
            return
        attr = dict(attrs)
        classes = set((attr.get("class") or "").split())
        if self.capture == "p" and classes & {"Inline-Template", "Template-Fact"}:
            self.capture = ""
        style = (attr.get("style") or "").replace(" ", "").lower()
        if (
            self.hidden
            or tag in SKIP
            or "hidden" in attr
            or attr.get("aria-hidden") == "true"
            or "display:none" in style
            or "visibility:hidden" in style
            or classes & {"reference", "mw-editsection", "metadata", "thumb", "noprint", "hatnote"}
        ):
            self.hidden.append(tag)
            return
        if re.fullmatch("h[2-6]", tag) or (tag == "p" and self.root and not self.excluded):
            self.capture = tag
            self.fragments = []
        if tag == "q" and self.capture == "p":
            self.capture = ""

    def handle_data(self, data: str) -> None:
        if self.capture == "p" and self.hidden and "citation needed" in data.casefold():
            self.capture = ""
        if self.capture and not self.hidden:
            self.fragments.append(data)

    def handle_endtag(self, tag: str) -> None:
        if self.hidden:
            if self.hidden[-1] == tag:
                self.hidden.pop()
            return
        if tag != self.capture:
            return
        value = unicodedata.normalize("NFC", " ".join("".join(self.fragments).split()))
        self.capture = ""
        if tag == "p":
            quoted = re.findall(r'"([^"]*)"|“([^”]*)”', value)
            if (
                len(value) >= 70
                and CUE.search(value)
                and not UNSAFE.search(value)
                and all(len(a or b) < 80 for a, b in quoted)
            ):
                self.sections[-1][1].append(value)
            return
        level = int(tag[1])
        if level <= self.root:
            self.root = 0
        if level <= self.excluded:
            self.excluded = 0
        if gameplay_heading(value, self.revision) and not self.root:
            self.sections.append((value, []))
            self.root = level
        elif self.root and not self.excluded and SIDE.search(value):
            self.excluded = level


def extract(html: str, revision: int | None = None) -> tuple[str, str]:
    """Return a heading or rejection code and up to 3,200 characters in whole paragraphs."""
    if re.search(
        r"incorporates (?:material|text) from|copied from|additional attribution", html, re.I
    ):
        return "check_attribution", ""
    article = Article(revision)
    article.feed(html)
    article.close()
    if not article.sections:
        return "no_gameplay_section", ""
    if len(article.sections) != 1:
        return "ambiguous_section", ""
    section, paragraphs = article.sections[0]
    passage = ""
    for paragraph in paragraphs:
        candidate = (passage + "\n\n" + paragraph).strip()
        if len(candidate) > 3200:
            break
        passage = candidate
    if len(passage) < 140:
        return "insufficient_prose", ""
    return section, passage
