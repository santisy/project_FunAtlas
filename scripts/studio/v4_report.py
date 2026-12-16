"""Render the checked English technical report without a web service or client scripts."""

import argparse
import base64
import json
import re
from hashlib import sha256
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

from markdown_it import MarkdownIt

from funatlas.studio.genres import LABELS

from .field.audit import PUBLIC, require
from .isolation import ROOT
from .package import BLOCK, read

PAGE = ROOT / "docs/v04/report.md"
STYLES = Path(__file__).with_name("report") / "report.css"
REMOTE = "https://github.com/santisy/project_FunAtlas"
MARKDOWN = MarkdownIt("commonmark", {"html": False}).enable("table")


def typeset(source: str) -> str:
    """Keep table alignment inside the one approved stylesheet."""
    tokens = MARKDOWN.parse(source)
    for token in tokens:
        if token.type in {"th_open", "td_open"} and "style" in token.attrs:
            rule = token.attrs.pop("style")
            require(
                rule in {"text-align:left", "text-align:right", "text-align:center"},
                "Unexpected format",
            )
            token.attrSet("class", rule.replace(":", "-"))
    return MARKDOWN.renderer.render(tokens, MARKDOWN.options, {})


def portable(source: str, entries: dict[str, bytes]) -> str:
    """Resolve local references before taking the Markdown out of the source tree."""

    def link(match):
        href = match[1]
        parts = urlsplit(href)
        if parts.scheme == "https" and parts.hostname and parts.username is None:
            return match[0]
        require(
            not parts.scheme and not parts.netloc and not parts.query and parts.path,
            f"Invalid report link {href}",
        )
        target = (PAGE.parent / parts.path).resolve()
        key = target.relative_to(ROOT).as_posix()
        require(key in entries, f"Unbundled report reference {key}")
        if parts.fragment:
            headers = re.findall(r"^#+ (.+)$", entries[key].decode(), re.MULTILINE)
            anchors = {re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-") for h in headers}
            require(parts.fragment in anchors, f"Missing report anchor {href}")
        anchor = "#" + parts.fragment if parts.fragment else ""
        return f"]({REMOTE}/blob/main/{key}{anchor})"

    require("![" not in source, "Report images must be bundled locally")
    result = re.sub(r"\]\(([^\s()]+)\)", link, source)
    # Markdown also accepts reference links, autolinks and links with a title.
    for token in MARKDOWN.parse(result):
        for part in token.children or []:
            if part.type == "link_open":
                href = part.attrGet("href")
                url = urlsplit(href)
                require(
                    url.scheme == "https" and url.hostname and url.username is None,
                    f"Unresolved report URL {href}",
                )
    return result


def encode(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def coverage(stats: dict) -> str:
    rows = stats["source_coverage"]
    require(set(rows) == set(LABELS), "Expected one set of counts for each discovery group")
    values = [
        ("catalog", "Games listed"),
        ("with_players", "With player notes"),
        ("players", "Player accounts"),
        ("changes", "Dated changes"),
    ]
    counts = []
    for name, label in values:
        amount = sum(g[name] for g in rows.values())
        counts.append(f"<div><dt>{label}</dt><dd>{amount:,}</dd></div>")
    marks = []
    for name in LABELS:
        info = rows[name]
        n, total = info["with_players"], info["catalog"]
        require(
            0 <= n <= total and total > 0 and info["players"] >= n and info["changes"] >= 0,
            "Inconsistent population counts",
        )
        title = escape(name.capitalize())
        marks.append(
            f'<div><span>{title}</span><meter min="0" max="{total}" value="{n}" '
            f'aria-label="{title} games with player accounts"></meter>'
            f"<b>{n:,} <small>/ {total:,}</small></b></div>"
        )
    return (
        '<p class="label">Study edition &nbsp; / &nbsp; Before the two updates</p>'
        f'<dl class="metrics">{"".join(counts)}</dl>'
        "<figure><figcaption>Games with at least one player account in the study edition</figcaption>"
        f"{''.join(marks)}<p>Steam reviews and public discussions. Each title belongs to one "
        "discovery group. Sampling depth varies by group.</p></figure>"
    )


def render(source: str, stats: dict) -> bytes:
    require(re.fullmatch("[0-9a-f]{64}", stats["revision"]), "Expected a dataset digest")
    chapters = re.split(r"^## (.+)$", source, flags=re.MULTILINE)
    cover, *rest = chapters
    require(
        cover.startswith("# ") and len(rest) >= 2 and not len(rest) % 2,
        "The report needs a title and sections",
    )
    title, intro = cover[2:].split("\n", 1)
    sections = []
    nav = []
    for i, (heading, content) in enumerate(zip(rest[::2], rest[1::2], strict=True), start=1):
        name = escape(heading.strip())
        nav.append(f'<a href="#p{i}"><span>{i:02d}</span>{name}</a>')
        sections.append(
            f'<section id="p{i}"><p class="label">Research note &nbsp; / &nbsp; {i:02d}</p>'
            f"<h2>{name}</h2>{typeset(content)}</section>"
        )
    css = read(STYLES)
    logo = encode(read(ROOT / "brand/funatlas.svg"))
    output = f"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'sha256-{encode(sha256(css).digest())}'; form-action 'none'; base-uri 'none'">
<meta name="referrer" content="no-referrer">
<title>FunAtlas · {escape(title)}</title>
<link rel="icon" href="data:image/svg+xml;base64,{logo}">
<style>{css.decode()}</style>
</head><body id="top">
<header><a href="#top"><img src="data:image/svg+xml;base64,{logo}" width="54" height="54" alt="">FunAtlas</a>
<span>Technical report &nbsp; / &nbsp; 0.4</span></header>
<main><div class="cover"><p class="label">AI game development &nbsp; / &nbsp; December 2026</p>
<h1>{escape(title)}</h1>{typeset(intro)}{coverage(stats)}</div>
<div class="reading"><nav aria-label="Contents"><strong>In this report</strong>{"".join(nav)}</nav>
<article>{"".join(sections)}</article></div></main>
<footer><b>FunAtlas 0.4</b><p>Study edition SHA-256 <code>{stats["revision"]}</code></p>
<p>This document works offline. Source links open at their current locations on GitHub.
For the exact revision use the accompanying source archive and verify its checksums.</p>
<a href="#top">Back to the top ↑</a></footer>
</body></html>
"""
    require(not BLOCK.search(output), "Unexpected report content")
    return output.encode()


def build(stats: dict, entries: dict[str, bytes]) -> tuple[bytes, bytes]:
    source = entries[PAGE.relative_to(ROOT).as_posix()].decode()
    text = portable(source, entries)
    return text.encode(), render(text, stats)


def verify_browsers(body: bytes, revision: str, entries: dict[str, bytes]) -> None:
    """Tie each browser run to the exact report and dataset offered for download."""
    digest = sha256(body).hexdigest()
    sections = body.count(b'<section id="p')
    for browser in ("chromium", "webkit"):
        check = json.loads(entries[f"docs/v04/studio/{browser}-report.json"])
        pages = check["pages"]
        require(
            check["engine"] == browser
            and check["sha256"] == digest
            and [p["width"] for p in pages] == [1440, 1024, 390, 320]
            and sections >= 6
            and all(
                p["dataset"] == revision
                and p["sections"] == sections
                and not p["overflow"]
                and p["externalRequests"] == 0
                for p in pages
            ),
            f"The report differs from its {browser} run or the tested dataset",
        )


if __name__ == "__main__":
    from .package import sources

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", required=True, type=Path)
    args = p.parse_args()
    if args.out.suffix != ".html" or args.out.is_symlink():
        p.error("Choose a regular HTML output")
    args.out.parent.mkdir(exist_ok=True, parents=True)
    _, body = build(json.loads(read(PUBLIC / "audit.json")), sources())
    args.out.write_bytes(body)
    print(args.out, sha256(body).hexdigest())
