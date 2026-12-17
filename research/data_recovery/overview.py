"""Compute the project overview from the exact public edition shipped in the wheel."""

import argparse
import csv
import json
from collections import Counter
from html import escape
from pathlib import Path

from funatlas.studio import snapshot
from funatlas.studio.genres import LABELS
from research.label_recovery.panel import check

from . import (
    breadth,
    edition,
    expansion,
    pipeline_figure,
    public_edition,
    release_sample,
    single_audit,
    single_screen,
    source_figure,
    supplement,
    title_counts,
)

ROOT = Path("docs/v05")
LABEL = {
    "deckbuilder": "Deckbuilding",
    "puzzle": "Puzzles",
    "management": "Management",
    "idle": "Idle",
    "arcade": "Arcade",
    "tabletop": "Tabletop",
}


def ranges(name):
    if name.startswith("breadth-"):
        return "coverage", breadth.PANEL[name[-1]]
    wave, sections = release_sample.selection(name)
    if name in single_screen.WAVES:
        return wave, (*sections, ("control", 0, None))
    return wave, sections


def phase(name, covered):
    """Count each draw exactly once, including the diagnostic controls."""
    if name.startswith("personal-"):
        from . import personal_stage, personal_trial

        wave = name.removeprefix("personal-")
        entries, _, _ = personal_stage.public(wave)
        inputs, study, *_ = personal_trial.paths(wave)
        summary = json.loads(study.read_bytes())
        count = json.loads(inputs.read_bytes())["selected"]["count"]
        check(
            covered[wave, "personal"] == 0 and count == summary["count"],
            "Repeated or changed personal draw",
        )
        covered[wave, "personal"] = count
        return dict(
            name=name,
            total=count,
            control=0,
            candidate=summary["outcomes"]["supported"],
            checked=len(entries),
            released=len(entries),
        )
    if name in public_edition.INDIVIDUAL:
        return individual_phase(name)
    wave, sections = ranges(name)
    plan = json.loads((expansion.PUBLIC / (wave + ".json")).read_bytes())
    total = priority = 0
    for kind, start, take in sections:
        count = plan["groups"][kind]["count"]
        first = plan["width"] * start
        size = count - first if take is None else min(count - first, take * plan["width"])
        check(size > 0 and covered[wave, kind] == first, "Gap or overlap in production draw")
        covered[wave, kind] += size
        total += size
        if kind == "priority":
            priority += size
    folder = supplement.DEST / name
    stage = json.loads((folder / "manifest.json").read_bytes())
    if name in single_screen.WAVES:
        approved = single_audit.public(name)[0]["potential"]
    else:
        approved = stage["scope"]["ok"]
    with (folder / "reviews.tsv").open(newline="") as stream:
        rows = list(csv.DictReader(stream, delimiter="\t", strict=True))
    check(len(rows) == stage["counts"]["passed"] <= approved <= total, "Review totals disagree")
    return dict(
        name=name,
        total=total,
        control=total - priority,
        candidate=approved,
        checked=sum(r["mask"] != "unsampled" for r in rows),
        released=len(rows),
    )


def individual_phase(name):
    """An audit of the original batch never creates another extraction or model pass."""
    from . import direct_stage

    stage = json.loads((supplement.DEST / name / "manifest.json").read_bytes())
    records, _ = direct_stage.public(name, stage)
    total = candidate = 0
    if name == "alternate":
        from . import alternate_pass

        proof = json.loads(alternate_pass.OUTPUT.read_bytes())["priority"]
        total, candidate = proof["rows"], proof["outcomes"]["supported"]
        check(len(records) <= candidate <= total, "Unexpected alternate census counts")
    return dict(
        name=name,
        total=total,
        control=0,
        candidate=candidate,
        checked=len(records),
        released=len(records),
    )


def overview():
    bundle = snapshot.load()
    doc, pack = bundle.manifest, bundle.pack
    record, stages = edition.read(doc.reviews)
    covered = Counter()
    phases = [phase(n, covered) for n in stages]
    before = record["channels"]
    stats = pack.stats()
    total = record["total"]
    genres = record["by_genre"]
    check(
        total["reviews"] == stats["steam_reviews"] == before["review"]
        and set(genres) == LABELS.keys()
        and all(genres[g]["reviews"] == pack.coverage_by_genre[g]["reviews"] for g in genres)
        and sum(p["released"] for p in phases) == total["added"]
        and sum(p["checked"] for p in phases) == record["direct"]
        and total["added"] == record["direct"] + record["unsampled"]
        and record["unsampled"] == doc.grades["cohort"]
        and total["games"] == stats["catalog"]
        and total["zero"] + total["with_reviews"] == total["games"]
        and sum(total[k] for k in ("zero", "one", "two_to_nine", "ten_plus")) == stats["catalog"]
        and total["previous"] + total["added"] == total["reviews"]
        and stats["changes"] - before["announcement"] == doc.grades["paired"] - record["direct"]
        and len(pack.apps) == record["searchable"] + stats["changes"] - before["announcement"],
        "Snapshot, manifest and per-game depth table differ",
    )
    return dict(
        reviews=doc.reviews,
        news=doc.news,
        revision=doc.revision,
        cutoff=record["cutoff"][:10],
        total=total,
        genres=genres,
        stats=stats,
        phases=phases,
        games=title_counts.games(bundle, record, stages),
        searchable=len(pack.apps),
        earlier_news=before["announcement"],
        listings=record["listings"],
    )


def svg(data):
    """Fixed grid, proportional bars for games only. Acquisition and release have different units."""
    t = data["total"]
    games = t["games"]
    additions = t["added"]
    colors = ("#acb5d2", "#ffae63", "#6858de", "#191740")
    description = (
        f"{t['captured']:,} distinct review texts across {games:,} listed games. "
        f"{t['reviews']:,} notes cover {t['with_reviews']:,} games, including "
        f"{t['first']:,} with their first review note in this release. "
        f"{t['zero']:,} games have none. See the accompanying table for all six groups."
    )
    items = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 590" width="960" height="590" role="img" aria-labelledby="title description">',
        '<title id="title">Steam review coverage in FunAtlas v0.5</title>',
        f'<desc id="description">{escape(description)}</desc>',
        '<rect width="960" height="590" rx="18" fill="#f7f7ff"/>',
        '<path d="M18 0H942Q960 0 960 18V180H0V18Q0 0 18 0Z" fill="#191740"/>',
        '<g font-family="Arial, Helvetica, sans-serif" fill="#191740">',
    ]

    def label(x, y, value, size=19, *, color="#191740", align="start", weight=400):
        value = escape(str(value))
        items.append(
            f'<text x="{x}" y="{y}" text-anchor="{align}" font-size="{size}" '
            f'font-weight="{weight}" fill="{color}">{value}</text>'
        )

    def rect(x, y, w, h, color):
        items.append(f'<rect x="{x:.2f}" y="{y}" width="{w:.2f}" height="{h}" fill="{color}"/>')

    label(34, 40, "Steam player reviews", 25, color="#ffffff", weight=700)
    label(925, 39, f"FunAtlas v0.5   /   {data['cutoff']} UTC", 18, color="#d8dcff", align="end")
    for x, value, text in [
        (155, t["captured"], "Distinct texts collected"),
        (472, t["reviews"], "Indexed review notes"),
        (791, t["with_reviews"], f"Games with notes / {games:,}"),
    ]:
        label(x, 112, f"{value:,}", 49, color="#ffffff", align="middle", weight=700)
        label(x, 146, text, 20, color="#d8dcff", align="middle")
    for x in (310, 630):
        rect(x, 74, 1, 76, "#575187")
    label(34, 216, "Discovery group", 18, weight=700)
    for x, name in ((333, "Texts"), (457, "Notes"), (573, "Added"), (925, "Games with notes")):
        label(x, 216, name, 18, align="end", weight=700)
    for i, key in enumerate(LABEL):
        row = data["genres"][key]
        y = 251 + i * 36
        if not i % 2:
            rect(22, y - 24, 916, 34, "#eceefe")
        label(34, y, LABEL[key])
        label(333, y, f"{row['captured']:,}", align="end")
        label(457, y, f"{row['reviews']:,}", align="end", weight=700)
        label(573, y, f"+{row['added']:,}", align="end", color="#4d45af")
        rect(613, y - 14, 157, 12, "#dde0f6")
        rect(613, y - 14, 157 * row["with_reviews"] / row["games"], 12, colors[2])
        label(925, y, f"{row['with_reviews']:,} / {row['games']:,}", align="end")
    label(34, 473, "Review notes per game", 21, weight=700)
    label(925, 473, f"+{additions:,} notes vs. v0.4 with both updates", 17, align="end")
    left = 34
    for i, (field, name) in enumerate(
        zip(
            ("zero", "one", "two_to_nine", "ten_plus"),
            ("with none", "with one", "with 2–9", "with 10+"),
            strict=True,
        )
    ):
        width = 892 * t[field] / games
        rect(left, 489, width, 19, colors[i])
        left += width
        x = 34 + i * 224
        rect(x, 530, 14, 14, colors[i])
        label(x + 23, 543, f"{t[field]:,} {name}", 18)
    label(
        34,
        575,
        "A review note records one player's account. Coverage does not measure how often an experience occurs.",
        16,
        color="#525575",
    )
    return "\n".join([*items, "</g>", "</svg>", ""])


def collection(flow, captured):
    """Explain which part of the archive contributed to the release."""
    t = flow["archive"]
    check(
        captured in (t["previous_captured"], t["cumulative_captured"]),
        "Unknown release input",
    )
    reach = (
        "The installed edition draws from both sets of pages."
        if captured == t["cumulative_captured"]
        else f"The installed edition still draws from the original {captured:,} texts. "
        "No observation from the additional pages is included yet."
    )
    median = (
        f"stayed at {t['median_cumulative']:g}"
        if t["median_previous"] == t["median_cumulative"]
        else f"rose from {t['median_previous']:g} to {t['median_cumulative']:g}"
    )
    rows = []
    for tag, label in (*LABEL.items(), (None, "**All games**")):
        r = flow["groups"][tag] if tag else t
        rows.append(
            f"| {label} | {r['previous_captured']:,} | {r['added']:,} | "
            f"{r['cumulative_captured']:,} | {r['gaining_games']:,} | {r['eligible']:,} |"
        )
    return [
        "## Where did the additional reviews come from?",
        "",
        f"We followed {t['streams']:,} game and language pairs across {t['pages']:,} older Steam pages. "
        f"The [archive](data/capture-depth.tsv) gained **{t['added']:,} distinct texts** "
        f"({t['added'] / t['previous_captured']:.1%}) across {t['gaining_games']:,} games. "
        f"The median across all {t['games']:,} games {median} texts. {reach}",
        "",
        "| Group | Original texts | Added texts | Combined texts | Games gaining texts | Added to screening |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
        *rows,
        "",
        f"The [original queue](data/screen-depth-method.md) supplied {flow['queued']:,} passages. "
        f"The [historical queue](data/older-queue.tsv) adds {t['eligible']:,} from {t['eligible_games']:,} "
        f"games for **{flow['combined']:,} total**. A queued passage is eligible for screening. "
        "A review must also pass extraction, source checks and the applicable audit before a note "
        "appears in search. The [counting method](data/capture-depth-method.md) explains why an "
        "edited review or a duplicate across games can count in the archive and miss the queue.",
        "",
    ]


def render(data):
    t, s = data["total"], data["stats"]
    stages = data["phases"]
    all_phases = Counter()
    for stage in stages:
        all_phases.update({k: v for k, v in stage.items() if k != "name"})
    one = t["median"]
    reviews = data["reviews"]
    news = data["news"]
    added_news = s["changes"] - data["earlier_news"]
    checked = all_phases["checked"]
    cohort = t["added"] - checked
    number = data["searchable"]
    flow = pipeline_figure.measures()
    receipt = pipeline_figure.CAPTURE.relative_to(ROOT)
    news_note = ""
    if news == "recheck":
        extra = source_figure.recoveries()
        news_note = (
            f"The [announcement recheck](data/news-recheck.md) recovered {extra['published']:,} "
            f"of the {extra['inputs']:,} proposals with incomplete forms in the original draw. "
            f"The chart includes {extra['approved']:,} additional model approvals. "
            "All four AI readers had to endorse each recovered record. "
            "The input count stays unchanged.\n\n"
        )
    lines = [
        "# What the optional v0.5 edition contains",
        "",
        f"**{number:,} searchable records across {s['catalog']:,} catalog games.** "
        f"The [review edition](../../eval/v05/editions/{reviews}.json) and "
        f"[change supplement](../../eval/v05/changes/{news}/manifest.json) add "
        f"{t['added']:,} Steam review notes and {added_news:,} historical changes to "
        f"[v0.4 with both review updates](../v04/updates.md#use-the-two-historical-updates). "
        f"The cutoff stays at {data['cutoff']} UTC. The [install guide](snapshot.md) covers local use and verification.",
        "",
        "[How we judge a review](data-methods.md) · [How to verify the counts](#verify-the-numbers)",
        "",
        "![Steam review texts, indexed observations, coverage and distribution by game](review-coverage.svg)",
        "",
        "## From collection to searchable records",
        "",
        "![Processing and release counts for player reviews and developer announcements](publication.svg)",
        "",
        "| Source | Input to this edition | Previous index | Added | Current index |",
        "| --- | ---: | ---: | ---: | ---: |",
        f"| [Steam reviews](data/capture-depth-method.md) | {t['captured']:,} texts | {t['previous']:,} | {t['added']:,} | **{t['reviews']:,}** |",
        f"| [Steam announcements](data/news-changes.md) | 100,022 items | {data['earlier_news']:,} | {added_news:,} | **{s['changes']:,}** |",
        f"| [Public discussions](../v04/community.md) | 2,740 posts | {s['discussion_notes']:,} | 0 | {s['discussion_notes']:,} |",
        f"| [Wikipedia](../v04/wiki.md) | 266 articles | {s['wiki_rules']:,} | 0 | {s['wiki_rules']:,} |",
        f"| [Store descriptions](../v02/data.md) | Earlier study | {data['listings']:,} | 0 | {data['listings']:,} |",
        f"| **Total** | | **{number - t['added'] - added_news:,}** | **{t['added'] + added_news:,}** | **{number:,}** |",
        "",
        news_note
        + "The input column counts distinct review texts within a game, individual news items, posts or articles. "
        "An article can supply several rules. Coverage and publication counts cannot be added across units. "
        f"The index also has {s['studies']} early research plans, excluded from every record count above. "
        "The public package contains attributed paraphrases, digests and locators. Source bodies remain private.",
        "",
        *collection(flow, t["captured"]),
        "## How much did the new review process keep?",
        "",
        "![Steam collection and the first v0.5 processing wave](review-pipeline.svg)",
        "",
        f"The [capture ledger]({receipt}) counts collection separately from release. "
        f"The [first queue](data/screen-depth-method.md) drew {flow['queued']:,} passages from "
        f"{flow['archive']['previous_captured']:,} distinct reviews. Each came from a different document. "
        f"Of {flow['frame']:,} candidates in wave one, {flow['seen']:,} were reserved for earlier studies "
        f"and {flow['frame'] - flow['seen'] - flow['drawn']:,} stayed outside this draw. "
        f"Flash received {flow['drawn']:,} passages. It abstained on {flow['skipped']:,} and "
        f"returned {flow['drawn'] - flow['draft'] - flow['skipped']:,} unusable drafts. "
        f"The remaining {flow['draft']:,} entered source checks. The first checks and second Decision score "
        f"left {flow['reread']:,} for another reading. Of {flow['scope']:,} reaching the scope check, "
        f"{flow['approved']:,} passed. The final blind audits withheld {flow['approved'] - flow['released']:,}, "
        f"leaving {flow['released']:,} new observations. "
        "[Why we changed the second classifier](data/index-ablation.md) · [Where player actions were lost](data/player-actions.md)",
        "",
        f"The [earlier study](data/review-loss.md) used 113,151 sampled passages and two updates. "
        f"The new production batches examined **{all_phases['total']:,} review passages**, "
        f"including {all_phases['control']:,} diagnostic controls. "
        f"{all_phases['candidate']:,} proposals survived the model checks. "
        f"The release added **{t['added']:,}** after the blind audits and duplicate checks. "
        "Some passages come from reviews sampled in the earlier study. Never add these two draw sizes to estimate unique coverage.",
        "",
        "| Review batch | Examined | Controls included | Passed model checks | Individually endorsed and kept | All kept |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for batch in stages:
        lines.append(
            f"| [{batch['name']}](../../eval/v05/reviews/{batch['name']}/manifest.json) | "
            f"{batch['total']:,} | {batch['control']:,} | {batch['candidate']:,} | "
            f"{batch['checked']:,} | {batch['released']:,} |"
        )
    actions = [batch for batch in stages if batch["name"].startswith("personal-")]
    if actions:
        lines += [
            "",
            "The [personal action study](data/personal-actions.md) examines previously unused "
            "first-person passages. An action requires a specific situation and something the author "
            "actually did. Two readers must endorse the whole account and both phrases. "
            "Two further readers check whether it describes a [response to gameplay](data/response-review.md). "
            "Only the personal batches listed in the table above count toward the review index. Each pair contributes one note.",
            "",
            "[![First-person review passages through extraction and two independent AI checks]"
            "(data/personal-actions.svg)](data/personal-actions.md)",
        ]
    if any(batch["name"].startswith("census-") for batch in stages):
        lines += [
            "",
            "A census row shows only new individual approvals from an earlier batch that failed "
            "its sample audit. Its extraction and model checks are counted once in the original row. "
            "The [census](../../research/data_recovery/census-plan.md) preserves the original failure "
            "and excludes every prior vote.",
        ]
    if any(batch["name"] == "alternate" for batch in stages):
        lines += [
            "",
            "The alternate batch covers [distinct passages](data/alternate-windows.md) from reviews "
            "whose first extract failed. This row counts passages routed to extraction. "
            "The [receipt](../../research/data_recovery/costs/alternate.json) also counts initial screens.",
        ]
    lines += [
        "",
        f"Of the new review notes, **{checked:,}** received two individual AI endorsements. "
        f"**{cohort:,}** came from batches that passed a sample audit and were outside the sample. "
        "These judgments do not establish that an observation is universally true. "
        "The first breadth panel included controls in its eligibility test. Later controls are diagnostic. "
        "The [two-cutoff experiment](data/production-cost.md) and [held-out replication](data/index-ablation.md) "
        "explain the change to the [single-screen procedure](../../research/data_recovery/screen-path-plan.md).",
        "",
        "## How uneven is coverage?",
        "",
        "[![How many games have zero, one, two to nine or ten or more review notes at each capture depth?](review-depth.svg)](games.csv)",
        "",
        title_counts.caption(data["games"])
        + " The chart combines differences in sampling, screening and source content. "
        "It cannot tell us which unexamined reviews would have qualified.",
        "",
        "[Look up all 7,300 games](games.csv) by title or Steam AppID. "
        "For each game, `previous_notes` includes both v0.4 review updates. "
        "Add `added_paired` and `added_cohort` to get `review_notes`. "
        "The last three columns cover separate sources. A game can have an announcement, discussion or rule without an indexed review.",
        "",
        f"{t['gaining']:,} titles gained a review note, **{t['first']:,} for the first time**. "
        f"{t['with_new_topic']:,} titles gained a previously unseen review topic. "
        f"The median is {one:g} review {'note' if one == 1 else 'notes'} per game. "
        f"{t['zero']:,} games have none, {t['one']:,} have one, {t['two_to_nine']:,} have two to nine and "
        f"{t['ten_plus']:,} have ten or more. "
        "A title without a note may still have captured text or evidence from another source.",
        "",
        "| Discovery group | Games | Texts | Review notes | Added | Titles with notes | First note | New topic |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for key, label in LABELS.items():
        r = data["genres"][key]
        lines.append(
            f"| {label} | {r['games']:,} | {r['captured']:,} | {r['reviews']:,} | "
            f"{r['added']:,} | {r['with_reviews']:,} | {r['first']:,} | {r['with_new_topic']:,} |"
        )
    lines += [
        "",
        "Discovery groups describe how titles entered the catalog. They are not a guarantee of genre fit. "
        "First note and new topic count distinct games. A single player report can suggest a design test. "
        "It cannot identify the effect of a rule change on enjoyment.",
        "",
        "## Verify the numbers",
        "",
        "Run from the complete checkout with dependencies installed. These commands use the public data offline.",
        "",
        "\x60\x60\x60sh",
        f"python -m research.data_recovery.edition {reviews} --table /tmp/funatlas-{reviews}.tsv",
        f"python -m research.data_recovery.snapshot {reviews} {news}",
        f"python -m research.data_recovery.link_bundle {reviews} {news}",
        "python -m research.data_recovery.link_report --check",
        "python -m research.data_recovery.overview --check",
        "\x60\x60\x60",
        "",
        "With the web dependencies and Playwright Chromium installed, "
        "run `NODE_PATH=web/node_modules node scripts/studio/data_charts.cjs` "
        "to verify both README images offline and check the charts for clipped labels and overlaps. Run the same command with `--write` after regenerating the data to refresh the PNGs. The [illustrations](../../brand/README.md) contain no data labels.",
        "",
        f"Combined dataset SHA-256 \x60{data['revision']}\x60.",
        "",
    ]
    return "\n".join(lines)


def poster_data(data):
    flow = pipeline_figure.measures()
    players, updates = source_figure.releases(data)
    added = players["released"] + updates["released"]
    return {
        "revision": data["revision"],
        "games": data["total"]["games"],
        "groups": len(data["genres"]),
        "archive": flow["archive"]["cumulative_captured"],
        "queue": flow["combined"],
        "reviews": data["total"]["reviews"],
        "players": dict(players),
        "updates": dict(updates),
        "before": data["searchable"] - added,
        "added": added,
        "searchable": data["searchable"],
    }


def readme(text, data):
    t, stats = data["total"], data["stats"]
    flow = pipeline_figure.measures()
    archive = flow["archive"]["cumulative_captured"]
    players, changes = source_figure.releases(data)
    first = (
        f"[![FunAtlas v0.5. From player reviews to design evidence. {t['games']:,} games, "
        f"{archive:,} distinct Steam reviews, {flow['combined']:,} passages selected for screening "
        f"and {t['reviews']:,} searchable review notes.](docs/v05/archive.png)](#whats-in-the-data)"
        "\n\n"
        "**FunAtlas gives AI game makers a way to research, challenge and playtest design ideas.** "
        "Ask a question over MCP, inspect the player accounts behind an answer, then give "
        "FunAtlas a browser build to try. Each playtest comes with a replay."
        "\n\n"
        f"The [v0.5 dataset](docs/v05/overview.md) contains **{data['searchable']:,} searchable records**. "
        "The archive counts distinct reviews within each game. "
        + (
            f"The current index draws on the first {t['captured']:,} reviews. "
            "[See which historical reviews the index includes.](docs/v05/overview.md#where-did-the-additional-reviews-come-from)"
            if t["captured"] < archive
            else "[See how the review sample was selected.](docs/v05/overview.md#where-did-the-additional-reviews-come-from)"
        )
    )
    details = [
        "**What do players do when they get stuck?** In *The Elision Effect*, one player "
        "looked up a guide. In *Spring Tales*, another solved a puzzle with a friend's help. A *Netoo* "
        "player stopped for the day. An agent testing a hint system could track each of "
        "those outcomes separately. [Read the four source accounts.](docs/v05/data/response-review.md)",
        "",
        f"[![New in v0.5. Flash read {players['total']:,} review passages and {changes['total']:,} "
        f"announcement passages. After checks and audits, {players['released']:,} review notes and "
        f"{changes['released']:,} developer updates entered search.]"
        "(docs/v05/release.png)](docs/v05/overview.md#from-collection-to-searchable-records)",
        "",
        "Gemini Decision 2 prioritizes review passages. DeepSeek Flash drafts and checks "
        "individual claims. Independent AI readers audit selected batches and individual records. "
        f"Of {t['added']:,} new review notes, {players['checked']:,} were individually endorsed "
        f"and {t['added'] - players['checked']:,} came from batches that passed a sample audit.",
        "",
        f"The [installed snapshot](docs/v05/snapshot.md) includes **{t['reviews']:,} Steam review notes** "
        f"from {t['with_reviews']:,} games, {stats['changes']:,} dated changes, {stats['discussion_notes']:,} discussion posts, "
        f"{stats['wiki_rules']:,} Wikipedia rule summaries and {data['listings']:,} store leads. "
        f"Compared with v0.4 and both updates, **{t['first']:,} games gained a first review note**.",
        "",
        "[Browse by game](docs/v05/games.csv) · [Export the dataset](docs/v05/tables.md) · "
        "[Review pipeline](docs/v05/review-pipeline.svg) · [Audit breakdown](docs/v05/publication.svg) · "
        "[Six game groups](docs/v05/overview.md#where-did-the-additional-reviews-come-from) · "
        "[Verify the data](docs/v05/overview.md#verify-the-numbers)",
    ]
    for name, body in (("headline", first), ("data", "\n".join(details))):
        start, end = f"<!-- v05-{name} -->", f"<!-- /v05-{name} -->"
        check(
            text.count(start) == text.count(end) == 1 and text.index(start) < text.index(end),
            "Expected one README section",
        )
        before, after = text.split(start)
        text = before + start + "\n" + body + "\n" + end + after.split(end)[1]
    return text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    data = overview()
    home = Path("README.md")
    for path, result in [
        (ROOT / "poster-data.json", json.dumps(poster_data(data), indent=2) + "\n"),
        (pipeline_figure.CHART, pipeline_figure.svg(pipeline_figure.measures())),
        (source_figure.CHART, source_figure.svg(data)),
        (title_counts.CHART, title_counts.svg(data["games"])),
        (title_counts.GAMES, title_counts.table(data["games"])),
        (ROOT / "review-coverage.svg", svg(data)),
        (ROOT / "overview.md", render(data)),
        (home, readme(home.read_text(), data)),
    ]:
        if args.check:
            check(path.read_bytes() == result.encode(), "Stale project overview")
        else:
            path.write_bytes(result.encode())
    print(data["revision"], data["searchable"])


if __name__ == "__main__":
    main()
