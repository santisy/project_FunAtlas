"""Build the GitHub review chart and title lookup from the public v0.4 ledgers."""

import argparse
import csv
import io
import json
from collections import Counter
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[3]


def table(path):
    with path.open(encoding="utf-8", newline="") as stream:
        yield from csv.DictReader(stream, delimiter="\t")


def counts(folder):
    """Keep the earlier notes separate from the yield of the three sampling runs."""
    sampled, kept = Counter(), Counter()
    for item in table(folder / "field/decisions.tsv"):
        if item["sample"] in ("patch", "discussion"):
            continue
        if not item["sample"].startswith(("en-", "zh-")):
            raise ValueError("Unclassified passage")
        app = int(item["app"])
        sampled[app] += 1
        kept[app] += item["outcome"] == "published"

    games = {}
    for row in table(folder / "field/by-game.tsv"):
        app = int(row["app"])
        reviews = int(row["review_documents"])
        if app in games or row["title"].lstrip().startswith(("=", "+", "-", "@")):
            raise ValueError("Duplicate app or unsafe CSV title")
        if reviews != int(row["reviews"]) or reviews < kept[app]:
            raise ValueError("Review notes no longer correspond to distinct texts")
        games[app] = dict(
            app=app,
            title=row["title"],
            genre=row["genre"],
            sample=row["design_sample"],
            review_inputs=int(row["review_inputs"]),
            sampled_passages=sampled[app],
            new_notes=kept[app],
            earlier_notes=reviews - kept[app],
            steam_notes=reviews,
            review_topics=int(row["review_topics"]),
        )
    if sampled.keys() - games.keys():
        raise ValueError("Sampled game missing from the catalog")

    for name in ("backfill", "depth-round"):
        packets = json.loads((folder / name / "selection.json").read_bytes())["packets"]
        report = json.loads((folder / name / "summary.json").read_bytes())
        for case in report["cases"]:
            game = games[case["app"]]
            if (case["before"], case["topics"]) != (game["steam_notes"], game["review_topics"]):
                raise ValueError("Update does not start at the preceding edition")
            game["sampled_passages"] += len(packets.pop(str(case["app"])))
            game["new_notes"] += case["reviews"]
            game["steam_notes"] += case["reviews"]
            game["review_topics"] += case["new_topics"]
        total = sum(g["steam_notes"] for g in games.values())
        if packets or total != report["optional_coverage"]["steam_reviews"]:
            raise ValueError("Unreconciled review update")
    return list(games.values())


def chart(games):
    n = len(games)
    notes = [g["steam_notes"] for g in games]
    inputs = sum(g["review_inputs"] for g in games)
    sampled = sum(g["sampled_passages"] for g in games)
    earlier = sum(g["earlier_notes"] for g in games)
    total = sum(notes)
    selected = total - earlier
    buckets = [
        ("None", notes.count(0), "#67808a"),
        ("1 note", notes.count(1), "#cc7132"),
        ("2–9 notes", sum(2 <= k < 10 for k in notes), "#178378"),
        ("10+ notes", sum(k >= 10 for k in notes), "#124544"),
    ]
    bars = []
    for i, (label, count, color) in enumerate(buckets):
        width = count / n * 520
        bars.append(f"""<g transform="translate(40 {340 + 43 * i})">
  <text y="6">{label}</text>
  <rect x="138" y="-10" width="520" height="20" rx="4" fill="#e1eae5"/>
  <rect x="138" y="-10" width="{width:.2f}" height="20" rx="4" fill="{color}"/>
  <text x="774" y="6" text-anchor="end" font-weight="700">{count:,}</text>
  <text x="880" y="6" text-anchor="end">{count / n:.1%}</text>
</g>""")
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 550" width="960" height="550" role="img" aria-labelledby="title desc">
<title id="title">Steam reviews across {n:,} games</title>
<desc id="desc">{inputs:,} distinct reviews supplied {sampled:,} sampled passages. The index contains {selected:,} new notes and {earlier} earlier notes. The median game has {median(notes):g} note.</desc>
<rect width="960" height="550" rx="18" fill="#f6f6ef"/>
<path d="M18 0H942Q960 0 960 18V212H0V18Q0 0 18 0Z" fill="#10373a"/>
<g font-family="Arial, Helvetica, sans-serif" fill="#10373a" font-size="21">
  <g fill="#ffffff" text-anchor="middle">
    <text x="40" y="42" font-size="24" font-weight="700" text-anchor="start">Steam reviews across {n:,} games</text>
    <text x="920" y="41" font-size="18" text-anchor="end" fill="#bde8da">v0.4 with both updates</text>
    <g font-size="49" font-weight="700">
      <text x="160" y="119">{inputs:,}</text>
      <text x="480" y="119">{sampled:,}</text>
      <text x="800" y="119" fill="#ffc184">{selected:,}</text>
    </g>
    <path d="M294 110h46m-13 -13 13 13-13 13M614 110h46m-13 -13 13 13-13 13" stroke="#80bcae" stroke-width="3" fill="none"/>
    <text x="160" y="154">Distinct review texts</text>
    <text x="480" y="154">Passages sampled</text>
    <text x="800" y="154">New notes retained</text>
    <g fill="#bde8da" font-size="18">
      <text x="160" y="184">{inputs / n:.2f} per game</text>
      <text x="480" y="184">{sampled / n:.2f} per game</text>
      <text x="800" y="184">{selected / sampled:.1%} of sampled passages</text>
    </g>
  </g>
  <rect y="212" width="960" height="58" fill="#d8eee5"/>
  <text x="480" y="249" text-anchor="middle" font-size="23" font-weight="700">{selected:,} new + {earlier:,} earlier = {total:,} Steam review notes in the index</text>
  <g font-size="18" font-weight="700" fill="#466067">
    <text x="40" y="306">Review notes per game</text>
    <text x="814" y="306" text-anchor="end">Games</text>
    <text x="920" y="306" text-anchor="end">Share</text>
  </g>
  {chr(10).join(bars)}
  <path d="M40 495H920" stroke="#c6d4ce"/>
  <text x="40" y="528" font-weight="700">Mean {total / n:.2f} per game</text>
  <text x="480" y="528" text-anchor="middle">Median {median(notes):g}</text>
  <text x="920" y="528" text-anchor="end">{sum(k > 0 for k in notes):,} games with notes</text>
</g>
</svg>
"""


def artifacts(games):
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=list(games[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(games)
    return {"review-flow.svg": chart(games), "reviews.csv": out.getvalue()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Replace the two generated files")
    args = parser.parse_args()
    for name, content in artifacts(counts(ROOT / "eval/v04")).items():
        target = ROOT / "docs/v04" / name
        if args.write:
            target.write_bytes(content.encode())
        elif target.read_bytes() != content.encode():
            raise SystemExit(f"Stale {name}. Run with --write to rebuild.")


if __name__ == "__main__":
    main()
