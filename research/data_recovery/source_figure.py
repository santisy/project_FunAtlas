"""Compare review and change release ledgers while keeping their input units distinct."""

from collections import Counter
from html import escape
from pathlib import Path

from research.label_recovery.panel import check

from . import expansion, news_edition, news_screen
from .pipeline_figure import read
from .queue import file_hash

CHART = Path("docs/v05/publication.svg")


def recoveries():
    from . import news_recheck

    path = news_recheck.release.MANIFEST
    check(file_hash(path) == news_recheck.MANIFEST_SHA, "Changed recovery manifest")
    info = read(path)
    check(
        file_hash(news_recheck.release.DATA) == info["data"]
        and 0 <= info["published"] <= info["eligible"] <= min(info["prior"], info["second"])
        and max(info["prior"], info["second"]) <= info["approved"] <= info["inputs"],
        "Changed recovery counts",
    )
    return info


def releases(data):
    """Aggregate distinct draws. A later census can add publications without another read."""
    reviews = Counter()
    changes = Counter()
    for row in data["phases"]:
        reviews.update({k: v for k, v in row.items() if k != "name"})
    reviews.update(previous=data["total"]["previous"], indexed=data["total"]["reviews"])
    original = "confirmation" if data["news"] == "recheck" else data["news"]
    for part in news_screen.COHORTS:
        receipt = read(expansion.PUBLIC / f"news-changes-{part}.json")
        screen = read(expansion.PUBLIC / f"news-screen-{part}.json")
        article, manifest = news_edition.raw_files(part)
        issued = read(manifest)
        count = issued["additions"]
        eligible = receipt["outcomes"]["supported"]
        check(
            issued["part"] == receipt["part"] == screen["part"] == part
            and file_hash(article) == issued["data"]
            and screen["positions"] == [changes["total"], changes["total"] + receipt["rows"]]
            and receipt["rows"] == sum(receipt["outcomes"].values()) == screen["total"]
            and count == issued["readings"]["paired"]
            and count + len(issued["excluded"])
            <= eligible
            <= receipt["proposed"]
            <= receipt["rows"],
            "Unreconciled announcement publication",
        )
        changes.update(total=receipt["rows"], candidate=eligible, released=count, checked=count)
        if part == original:
            break
    else:
        raise ValueError("Unknown announcement edition")
    if data["news"] == "recheck":
        recovery = recoveries()
        check(
            recovery["inputs"] <= changes["total"] - changes["candidate"],
            "Recovered passages already counted",
        )
        # Re-reading the same proposals adds no passage to the input denominator.
        changes.update(
            candidate=recovery["approved"],
            released=recovery["published"],
            checked=recovery["published"],
        )
    changes.update(previous=data["earlier_news"], indexed=data["stats"]["changes"])
    for r in (reviews, changes):
        check(
            r["total"] >= r["candidate"] >= r["released"] >= r["checked"] >= 0
            and r["released"] + r["previous"] == r["indexed"],
            "Release totals disagree",
        )
    remaining = data["stats"]["discussion_notes"] + data["stats"]["wiki_rules"] + data["listings"]
    check(
        reviews["indexed"] + changes["indexed"] + remaining == data["searchable"],
        "Source totals disagree",
    )
    return reviews, changes


def svg(data):
    players, developers = releases(data)
    added = players["released"] + developers["released"]
    total = data["searchable"]
    out = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="960" height="594" viewBox="0 0 960 594" role="img" aria-labelledby="title desc">',
        '<title id="title">From selected Steam passages to published evidence</title>',
        f'<desc id="desc">Of {total:,} searchable records, {added:,} are new in v0.5. The two paths added {players["released"]:,} review notes and {developers["released"]:,} developer changes. Colors distinguish individual AI endorsements from sample-audited releases.</desc>',
        '<rect width="960" height="594" rx="20" fill="#f7f7ff"/>',
        '<path d="M20 0H940Q960 0 960 20V121H0V20Q0 0 20 0Z" fill="#191740"/>',
        '<g font-family="Arial, Helvetica, sans-serif">',
    ]

    def text(x, y, value, size=18, weight=400, color="#191740", align="start"):
        out.append(
            f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{color}" text-anchor="{align}">{escape(value)}</text>'
        )

    def bar(x, y, w, color):
        if w > 0:
            out.append(f'<rect x="{x}" y="{y}" width="{w}" height="14" rx="2" fill="{color}"/>')

    text(32, 48, "How much evidence reached the index?", 28, 700, "#ffffff")
    text(925, 46, "FUNATLAS   /   v0.5", 16, 700, "#d8dcff", "end")
    text(
        32,
        91,
        f"{total - added:,} earlier   +   {added:,} added   =   {total:,} searchable records",
        22,
        600,
        "#ffce74",
    )
    for i, (group, name) in enumerate(
        ((players, "Player reviews"), (developers, "Developer announcements"))
    ):
        x = 32 + 466 * i
        right = x + 425
        text(x, 165, name, 24, 700)
        for j, (key, label) in enumerate(
            (
                ("total", "Passages selected"),
                ("candidate", "Eligible after model checks"),
                ("released", "New records published"),
            )
        ):
            y = 211 + 42 * j
            text(x, y, label, 18, 600 if j == 2 else 400)
            text(right, y, f"{group[key]:,}", 22, 700, align="end")
        bar(x, 317, 425, "#ffa356")
        bar(x, 317, round(425 * group["checked"] / group["released"]), "#5245cf")
        for j, (n, color, legend) in enumerate(
            (
                (group["checked"], "#5245cf", "individually endorsed"),
                (group["released"] - group["checked"], "#ffa356", "from sample-audited batches"),
            )
        ):
            y = 365 + j * 32
            bar(x, y - 13, 14, color)
            text(x + 26, y, f"{n:,} {legend}", 18)
        text(
            x,
            443,
            f"{group['previous']:,} earlier + {group['released']:,} added",
            18,
            color="#525778",
        )
        text(x, 486, f"{group['indexed']:,} indexed", 32, 700)
    out.append('<path d="M477 145V492M32 514H928" stroke="#d4d7f4" stroke-width="2"/>')
    text(
        32,
        546,
        "Bars divide published additions by audit type. Individual endorsement requires two separate AI readings.",
        17,
    )
    text(
        32,
        575,
        "The two sources use different selection rules. The index also includes discussions, wiki rules and listings.",
        17,
    )
    return "\n".join([*out, "</g>", "</svg>", ""])
