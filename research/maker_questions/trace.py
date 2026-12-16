"""Exploratory source trace. Never add a matched excerpt to the serving collection."""

import argparse
import json
import re
from collections import Counter
from pathlib import Path

from scripts.studio.field.audit import PUBLIC, require, tsv
from scripts.studio.field.capture import CUTOFF, digest, streams_for
from scripts.studio.field.depth_search import editions
from scripts.studio.field.replay import read
from scripts.studio.field.selection import windows
from scripts.studio.reference_check import write

from .run import questions

# First question from each group. The first expression is mandatory. Rank by the
# number of different optional cues within a contiguous safety-screened excerpt.
PATTERNS = {
    "m01": (
        r"\bundo(?:ing|s)?\b",
        r"unlimit|infinite|as many|without limit|no limit",
        r"experimen|try(?:ing)? (?:out|new|things|different)|trial and error|explor|risk|afraid|fear",
    ),
    "m05": (
        r"\bpaus(?:e|ed|ing)\b",
        r"command|give orders|issue orders|queue|assign|build|order units|set orders|direct (?:my|your)",
        r"while|during|then|before|still|let(?:s)? (?:me|you)|can ",
    ),
    "m09": (
        r"offline|while (?:you|i|away)|time away|logged (?:off|out)",
        r"summar|recap|report|screen|pop[- ]?up|window|shows?|displays?|breakdown|welcome back|tells? (?:me|you)",
        r"earn|gain|reward|income|progress|resource|collect",
    ),
    "m13": (
        r"\bre(?:tr(?:y|ies|ying)|start\w*|spawn\w*|set\w*)\b|try again|another (?:attempt|run)",
        r"instant|immediat|quick|right away|fast|no (?:delay|waiting|downtime)|straight back",
        r"d(?:ie|eath)|los(?:e|ing)|lost|fail|mistake|hit|miss",
    ),
    "m17": (
        r"\breference (?:card|sheet|guide)|\bplayer aid|cheat ?sheet|quick reference|turn (?:order |sequence )?card",
        r"turn|phase|round|steps?|sequence|action",
        r"each|everyone|my|your|player|personal|individual",
    ),
}
CUES = {q: [re.compile(p, re.I) for p in patterns] for q, patterns in PATTERNS.items()}
REACTION = re.compile(
    r"\b(?:I |my |me |love|hate|like|annoy|useful|help|satisf|appreciat|frustrat|glad|thank|feel|felt|enjoy|great|nice|fun\b)",
    re.I,
)
LIMIT = 12


def candidate(q, text):
    must, *optional = CUES[q]
    if not must.search(text):
        return None
    ranked = []
    for pos, s in windows(text, patch=False, chinese=False):
        if not must.search(s):
            continue
        count = sum(bool(p.search(s)) for p in optional)
        ranked.append((count, int(bool(REACTION.search(s))), len(s), -pos, s))
    return max(ranked) if ranked else None


def review_rows(capture, app):
    root = capture / str(app)
    seen = set()
    texts = set()
    for stream in streams_for(root):
        page = read(root / (stream + ".json"))
        require(
            page["app"] == app
            and page["stream"] == stream
            and page["until"] == int(CUTOFF.timestamp()),
            "Wrong page",
        )
        for r in page["records"]:
            key = r.get("dedup", r.get("gid", r["sha256"]))
            if key in seen or r["sha256"] in texts:
                continue
            seen.add(key)
            texts.add(r["sha256"])
            if r["channel"] == "review":
                require(digest(r["text"]) == r["sha256"], "Body drift")
                yield r


def prior():
    selected = {
        r["key"] for r in tsv(PUBLIC / "decisions.tsv") if r["sample"].startswith(("en-", "zh-"))
    }
    for name in ("backfill", "depth-round"):
        packets = read(PUBLIC.parent / name / "selection.json")["packets"]
        selected.update(key for batch in packets.values() for key in batch)
    return selected


def collect(capture, pack):
    first = questions()[::4]
    require(list(PATTERNS) == [r["id"] for r in first], "Question selection changed")
    attempted = prior()
    documents = {k.rsplit("-", 1)[0] for k in attempted}
    admitted = {n.source for n in pack.notes.values()}
    inputs = {int(r["app"]): int(r["review_inputs"]) for r in tsv(PUBLIC / "by-game.tsv")}
    stats = {}
    panels = []
    for item in first:
        q = item["id"]
        counts = Counter()
        picks = []
        for app, g in sorted(pack.genres.items()):
            if g != item["genre"]:
                continue
            total = 0
            for r in review_rows(capture, app):
                total += 1
                if r["language"] != "english" or r["created"] != r["updated"]:
                    continue
                counts["unchanged_english"] += 1
                pick = candidate(q, r["text"])
                if not pick:
                    continue
                score, reaction, _, neg, s = pick
                source = f"g{app}-r{r['sha256'][:14]}"
                key = source + "-" + digest(s)[:10]
                counts["candidate_documents"] += 1
                counts["both_optional_cues"] += score == 2
                counts["documents_previously_sampled"] += source in documents
                counts["documents_in_collection"] += source in admitted
                priority = (-score, -reaction, digest(q + "/" + key))
                start = len(r["text"][:-neg].encode())
                info = dict(
                    key=key,
                    app=app,
                    sha256=r["sha256"],
                    span=digest(s),
                    start=start,
                    end=start + len(s.encode()),
                    sampled=source in documents,
                    exact_window=key in attempted,
                    retained=source in admitted,
                )
                picks.append((priority, info, s))
            require(total == inputs[app], "Different input counts")
            counts["all_reviews"] += total
        ranked = sorted(picks, key=lambda r: r[0])[:LIMIT]
        records = []
        for slot, (_, _info, s) in enumerate(ranked, 1):
            records.append(dict(slot=slot, text=s))
        panels.append(
            dict(
                question=item["question"],
                criterion=item["criterion"],
                panel=len(panels) + 1,
                records=records,
            )
        )
        stats[q] = dict(counts=dict(counts), examples=[row[1] for row in ranked])
    return stats, panels


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "capture", type=Path, help="Private directory containing the five Steam groups"
    )
    cli.add_argument("private", type=Path, help="New private directory, never publish its contents")
    args = cli.parse_args()
    args.private.mkdir(mode=0o700, exist_ok=False)
    stats, panels = collect(args.capture, editions()[1])
    write(args.private / "trace.json", stats)
    with (args.private / "excerpts.json").open("x") as out:
        json.dump(panels, out, indent=2, ensure_ascii=False)
    print({k: len(v["examples"]) for k, v in stats.items()})


if __name__ == "__main__":
    main()
