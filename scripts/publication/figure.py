"""Draw the release graphic from the published source counts and the companion census."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs/demo"
INK = "#241F3B"
SUBTLE = "#574F69"
# All four icons are drawn in a 28 by 28 square.
SOURCES = (
    (
        "Steam reviews",
        "review",
        "#7255CB",
        '<path d="M4 3h20v16H13l-6 5v-5H4z"/><path d="M8 8h12M8 13h7"/>',
    ),
    (
        "Steam announcements",
        "announcement",
        "#E26B43",
        '<path d="M4 10h5l12-6v17L9 15H4zM9 10v5l3 8H8l-2-8M24 10q3 2 0 5"/>',
    ),
    (
        "Public discussions",
        "discussion",
        "#4274C2",
        '<path d="M3 4h17v11h-8l-5 4v-4H3zM12 19h5l5 4v-4h3V8h-2"/>',
    ),
    (
        "Wikipedia",
        "wiki",
        "#DB8A27",
        '<path d="M14 7Q9 3 3 5v16q6-2 11 2 5-4 11-2V5Q19 3 14 7v16"/>',
    ),
)


def counts() -> list[tuple[str, int, int, str, str]]:
    census = json.loads((ROOT / "research/companion/census.json").read_bytes())
    old = ROOT / "docs/v05"
    overview = (old / "overview.md").read_text()
    poster = json.loads((old / "poster-data.json").read_bytes())
    if poster["revision"] != census["base"]:
        raise ValueError("The collection inputs and reference notes must share a base.")
    rows = []
    for title, channel, color, path in SOURCES:
        m = re.search(rf"^\| \[{re.escape(title)}\]\([^)]+\) \| ([0-9,]+) ", overview, re.M)
        if not m:
            raise ValueError(f"Missing source count for {channel}")
        rows.append((title, int(m[1].replace(",", "")), census["channels"][channel], color, path))
    if sum(row[2] for row in rows) != census["references"]:
        raise ValueError("The chart needs every kind of reference.")
    return rows


def figure(*, small: bool = False) -> str:
    rows = counts()
    end = 372 if small else 852
    width, height = (392, 418) if small else (884, 300)
    gap, y0 = (89, 78) if small else (57, 101)
    peak = max(r[2] for r in rows)
    text = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">',
        '<title id="title">Source documents and reference notes</title>',
        '<desc id="desc">'
        + " ".join(
            f"{t} contributed {n:,} notes from a pool of {d:,} documents." for t, d, n, _, _ in rows
        )
        + "</desc>",
        f'<rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="18" fill="#FFFAF2" stroke="#E9E0D5" stroke-width="2"/>',
        '<g font-family="Arial, Liberation Sans, sans-serif" font-variant-numeric="tabular-nums">',
    ]

    def label(x, y, value, *, size=20, weight=400, anchor="start", color=INK):
        text.append(
            f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" text-anchor="{anchor}" fill="{color}">{escape(value)}</text>'
        )

    def bar(x, y, w, n, color):
        text.append(f'<rect x="{x}" y="{y}" width="{w}" height="10" rx="5" fill="#EDE6E1"/>')
        value = w * n / peak
        text.append(
            f'<rect x="{x}" y="{y}" width="{value:.2f}" height="10" rx="{min(5, value / 2):.2f}" fill="{color}"/>'
        )

    if small:
        label(20, 36, "Sources", weight=700)
        label(end, 36, "Reference notes", weight=700, anchor="end")
    else:
        label(32, 43, "Source", weight=700)
        label(492, 43, "Documents in scope", weight=700, anchor="end")
        label(end, 43, "Reference notes", weight=700, anchor="end")
    for i, (title, documents, notes, color, path) in enumerate(rows):
        y = y0 + i * gap
        line = y - (25 if small else 36)
        text.append(f'<path d="M{width - end} {line}H{end}" stroke="#DCD2CA"/>')
        x = width - end
        dy = y - (21 if small else 20)
        text.append(
            f'<g transform="translate({x} {dy})" fill="none" stroke="{color}" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round">{path}</g>'
        )
        label(x + 42, y, title, size=17 if small else 21, weight=700)
        if small:
            label(x + 42, y + 23, f"{documents:,} documents", size=16, color=SUBTLE)
            bar(x + 42, y + 39, end - x - 42, notes, color)
        else:
            label(492, y, f"{documents:,}", size=22, anchor="end", color=SUBTLE)
            bar(550, y - 12, 198, notes, color)
        label(end, y + 1, f"{notes:,}", size=21 if small else 24, weight=700, anchor="end")
    text.append("</g></svg>")
    return "\n".join(text) + "\n"


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    for small in (False, True):
        doc = DOCS / ("sources-small.svg" if small else "sources.svg")
        drawing = figure(small=small)
        if args.write:
            doc.write_text(drawing)
        if doc.read_text() != drawing:
            raise ValueError(f"Stale illustration in {doc.name}")


if __name__ == "__main__":
    main()
