"""Draw the Steam processing stages from public receipts, never from live API counts."""

import json
from collections import Counter
from html import escape
from pathlib import Path

from research.label_recovery.panel import check

from . import edition, expansion, inventory, older_queue, public_edition, supplement
from .claim_report import AUDITS

ROOT = Path("docs/v05")
CAPTURE = ROOT / "data/capture-depth.json"
CHART = ROOT / "review-pipeline.svg"
WAVE = (*public_edition.PANELS, "reach", "remainder")


def read(path):
    return json.loads(path.read_bytes())


def measures():
    archive = read(CAPTURE)
    total = archive["total"]
    titles, _ = edition.capture(True)
    counts = Counter()
    for title in titles:
        counts[title["genre"]] += title["captured_docs"]
    older = read(older_queue.PUBLIC)
    check(
        older == read(inventory.OLDER_MANIFEST)["queues"]["older"]
        and older["eligible"] == total["eligible"]
        and older["games"] == total["eligible_games"]
        and archive["by_genre"].keys() == counts.keys()
        and all(
            r["cumulative_captured"] == counts[genre] == r["previous_captured"] + r["added"]
            and r["eligible"] == older["reasons"][genre]["eligible"] <= r["added"]
            for genre, r in archive["by_genre"].items()
        ),
        "Historical review queues disagree",
    )
    check(
        total["cumulative_received"] - total["cumulative_invalid"] - total["cumulative_overlap"]
        == total["cumulative_captured"]
        == total["previous_captured"] + total["added"]
        and archive["through"] == total["streams"]
        and all(
            sum(r[k] for r in archive["by_genre"].values()) == total[k]
            for k in (
                "previous_captured",
                "added",
                "eligible",
                "streams",
                "cumulative_captured",
                "cumulative_received",
            )
        ),
        "Capture counts disagree",
    )
    base = read(expansion.PUBLIC / "coverage.json")
    plan = read(inventory.MANIFEST)
    queued = sum(batch["eligible"] for batch in plan["queues"].values())
    routes = Counter()
    for pool in base["per_pool"].values():
        routes.update(pool)
    seen = routes["study"] + routes["trial"]
    priority = base["groups"]["priority"]["count"]
    controls = base["groups"]["control"]["count"]
    eligible = routes.total() - seen
    calls = Counter()
    released = approved = direct = 0
    outcomes = Counter()
    for stage in WAVE:
        (path,) = (AUDITS.parent / "costs").glob(f"{stage}*.json")
        receipt = read(path)
        source = read(AUDITS / f"{stage}-sources.json")
        manifest = read(supplement.DEST / stage / "manifest.json")
        calls.update({k: v["attempts"] for k, v in receipt["flash"]["stages"].items()})
        outcomes.update(source["outcome"])
        approved += manifest["scope"]["ok"]
        released += manifest["counts"]["passed"]
        direct += sum(
            1
            for line in (supplement.DEST / stage / "reviews.tsv").read_text().splitlines()[1:]
            if line.split("\t")[5] != "unsampled"
        )
    drawn = priority + controls
    check(
        calls["literal-claim"] == drawn == outcomes.total() <= eligible
        and routes.total() <= queued == sum(plan["cohorts"].values())
        and set(plan["queues"]) == set(base["per_pool"])
        and priority == routes["prioritize"]
        and calls["clause-review"]
        >= calls["reread"]
        >= calls["scope-reader"]
        == outcomes["supported"]
        and approved >= released >= direct > 0
        and released == read(Path("eval/v05/editions/coverage.json"))["total"]["added"],
        "Review flow does not reconcile",
    )
    return dict(
        archive=total,
        groups=archive["by_genre"],
        queued=queued,
        combined=queued + total["eligible"],
        frame=routes.total(),
        seen=seen,
        drawn=drawn,
        controls=controls,
        priority=priority,
        skipped=outcomes["skipped"],
        draft=calls["clause-review"],
        reread=calls["reread"],
        scope=calls["scope-reader"],
        approved=approved,
        released=released,
        direct=direct,
    )


def svg(d):
    t = d["archive"]
    raw, unique = t["cumulative_received"], t["cumulative_captured"]
    old, extra = t["previous_captured"], t["added"]
    ink = "#191740"
    grey = "#525778"
    periwinkle = "#c5c9ff"
    white = "#ffffff"
    items = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="960" height="866" viewBox="0 0 960 866" role="img" aria-labelledby="title desc">',
        '<title id="title">From Steam reviews to design evidence</title>',
        f'<desc id="desc">{raw:,} rows yielded {unique:,} distinct reviews within games. The two queues contain {d["combined"]:,} passages. The first wave examined {d["drawn"]:,} passages from the original pages and added {d["released"]:,} notes.</desc>',
        '<rect width="960" height="866" rx="20" fill="#f7f7ff"/>',
        '<path d="M20 0H940Q960 0 960 20V234H0V20Q0 0 20 0Z" fill="#191740"/>',
        '<g font-family="Arial, Helvetica, sans-serif">',
    ]

    def text(x, y, value, size=18, color=ink, weight=400, align="start"):
        items.append(
            f'<text x="{x}" y="{y}" text-anchor="{align}" font-size="{size}" font-weight="{weight}" fill="{color}">{escape(value)}</text>'
        )

    def rect(x, y, w, h, color, r=4):
        items.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{color}"/>')

    text(32, 42, "From Steam reviews to design evidence", 29, white, 700)
    text(925, 40, "FUNATLAS   /   v0.5", 16, periwinkle, 700, "end")
    text(32, 104, f"{raw:,}", 38 if raw >= 1_000_000 else 46, white, 700)
    text(32, 134, "Review rows received", 19, periwinkle)
    items.append(
        '<path d="M267 98h55m-10 -10 10 10-10 10" stroke="#c5c9ff" stroke-width="3" fill="none"/>'
    )
    text(354, 104, f"{unique:,}", 38 if unique >= 1_000_000 else 46, "#ffce74", 700)
    text(354, 134, "Distinct texts within games", 19, periwinkle)
    text(926, 88, f"{t['cumulative_overlap']:,} overlaps removed", 19, white, 600, "end")
    text(926, 118, f"{t['cumulative_invalid']:,} invalid rows removed", 18, periwinkle, 400, "end")
    width = round(896 * old / unique)
    rect(32, 161, width - 2, 14, periwinkle)
    rect(32 + width + 2, 161, 894 - width, 14, "#ffce74")
    text(32, 207, f"{old:,} in the original capture", 19, white, 600)
    text(925, 207, f"+{extra:,} historical reviews collected", 19, "#ffce74", 600, "end")
    rect(0, 234, 960, 78, "#e4e6ff", 0)
    text(32, 267, f"{d['queued']:,} original", 22, ink, 700)
    text(339, 267, f"{t['eligible']:,} historical", 22, ink, 700)
    text(667, 267, f"{d['combined']:,} queued", 22, ink, 700)
    text(32, 294, "Includes the first wave", 17, grey)
    text(339, 294, f"From {t['eligible_games']:,} games", 17, grey)
    text(667, 294, "One passage per review", 17, grey)
    text(282, 279, "+", 30, "#5245cf", 700)
    text(608, 279, "=", 30, "#5245cf", 700)
    items.append('<g transform="translate(0 78)">')
    text(32, 278, "First wave · original queue", 25, ink, 700)
    text(925, 277, "Each count is a subset of the preceding row", 18, grey, 400, "end")
    text(32, 313, "PASSAGES", 14, grey, 700)
    text(305, 313, "COUNT", 14, grey, 700, "end")
    text(331, 313, "SHARE OF POOL", 14, grey, 700)
    text(530, 313, "WHAT HAPPENED", 14, grey, 700)
    stages = [
        (
            "Candidate pool",
            d["frame"],
            f"{d['seen']:,} reserved • {d['frame'] - d['seen'] - d['drawn']:,} outside the draw",
        ),
        (
            "Decision 2 draw",
            d["drawn"],
            f"{d['priority']:,} priority passages + {d['controls']:,} controls",
        ),
        (
            "Flash drafts",
            d["draft"],
            f"{d['skipped']:,} abstentions • {d['drawn'] - d['draft'] - d['skipped']:,} unusable drafts",
        ),
        (
            "Second reading",
            d["reread"],
            f"{d['draft'] - d['reread']:,} held by claim and topic checks",
        ),
        ("Scope check", d["scope"], f"{d['reread'] - d['scope']:,} held after the second reading"),
        (
            "Model approvals",
            d["approved"],
            f"{d['scope'] - d['approved']:,} withheld at the scope check",
        ),
        (
            "New review notes",
            d["released"],
            f"{d['approved'] - d['released']:,} withheld after the blind audit",
        ),
    ]
    for i, (name, n, detail) in enumerate(stages):
        y = 351 + 51 * i
        if i == 6:
            rect(16, y - 32, 928, 48, "#e4e6ff", 10)
        text(32, y, name, 18, ink, 700 if i == 6 else 500)
        text(305, y, f"{n:,}", 22, ink, 700, "end")
        rect(331, y - 15, 167, 14, "#dfe1f5")
        rect(331, y - 15, round(n * 167 / d["frame"]), 14, "#392db0" if i == 6 else "#6556ea")
        text(530, y, detail, 18, ink if i == 6 else grey)
    text(32, 724, f"{d['direct']:,} individually reviewed by two AIs", 20, ink, 700)
    text(
        925,
        724,
        f"{d['released'] - d['direct']:,} from sample-audited batches",
        20,
        ink,
        700,
        "end",
    )
    text(
        32,
        761,
        "Gemini Decision 2 screens passages. DeepSeek Flash writes and checks individual claims.",
        18,
        grey,
    )
    return "\n".join([*items, "</g>", "</g>", "</svg>", ""])
