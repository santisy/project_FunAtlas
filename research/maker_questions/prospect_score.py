"""Score blinded raw-window matches without publishing the underlying review text."""

import argparse
import re
from collections import Counter

from scripts.studio.field.audit import PUBLIC, require, tsv
from scripts.studio.field.precision_sample import file_hash
from scripts.studio.field.replay import read
from scripts.studio.reference_check import write

from .prospect import UNTIL, digest, opened
from .run import GROUPS, HERE, questions
from .score import LABELS, SOURCE, ratings
from .trace import prior

ROUTES = ("question", "expanded")
MAPPING = HERE / "prospect.json"
JUDGMENTS = HERE / "prospect.tsv"
OUTPUT = HERE / "prospect-score.json"
OFFSETS = HERE / "prospect-offsets.json"


def validate(report):
    require(
        set(report) == {"cutoff", "counts", "panel_sha256", "panels"}
        and report["cutoff"] == UNTIL
        and set(report["counts"]) == set(GROUPS)
        and re.fullmatch(r"[0-9a-f]{64}", report["panel_sha256"]),
        "Wrong source archive",
    )
    genres = {}
    reviews = Counter()
    for row in tsv(PUBLIC / "by-game.tsv"):
        genres[int(row["app"])] = row["genre"]
        reviews[row["genre"]] += int(row["review_inputs"])
    for genre, count in report["counts"].items():
        require(
            count["games"] == sum(v == genre for v in genres.values())
            and count["reviews"] == reviews[genre]
            and count["reviews"] >= count["unchanged_english"] >= count["documents"] > 0
            and count["passages"] >= count["documents"],
            "Capture totals disagree",
        )
    mapping = {}
    for i, (q, panel) in enumerate(zip(questions(), report["panels"], strict=True), 1):
        require(
            panel["panel"] == i
            and q["id"] == panel["id"]
            and panel["exploratory"] == ((i - 1) % 4 == 0),
            "Wrong assignment",
        )
        slots = {}
        for route in ROUTES:
            records = panel[route]
            require(
                [r["rank"] for r in records] == [1, 2, 3]
                and len({(r["app"], r["sha256"]) for r in records}) == 3,
                "Repeated review or missing rank",
            )
            for r in records:
                require(
                    set(r) == {"app", "start", "end", "sha256", "span", "slot", "rank"}
                    and genres[r["app"]] == q["genre"]
                    and r["end"] > r["start"] >= 0
                    and all(re.fullmatch(r"[a-f0-9]{64}", r[k]) for k in ("sha256", "span"))
                    and slots.setdefault(r["slot"], r["span"]) == r["span"],
                    "Bad archived window",
                )
        require(
            sorted(slots) == list(range(1, len(slots) + 1))
            and len(set(slots.values())) == len(slots),
            "Repeated or missing slot",
        )
        for slot in sorted(slots):
            mapping[str(i), str(slot)] = (q["id"], slots[slot])
    return mapping


def totals(cases):
    def hits(route):
        return dict(
            direct=[c["id"] for c in cases if c[route] == "direct"],
            related=[c["id"] for c in cases if c[route] != "none"],
        )

    return dict(
        n=len(cases),
        question=hits("question"),
        expanded=hits("expanded"),
        improved=[
            c["id"] for c in cases if LABELS.index(c["expanded"]) > LABELS.index(c["question"])
        ],
        worse=[c["id"] for c in cases if LABELS.index(c["expanded"]) < LABELS.index(c["question"])],
    )


def score():
    data = read(MAPPING)
    marks = ratings(tsv(JUDGMENTS), validate(data), SOURCE)
    attempted = prior()
    docs = {k.rsplit("-", 1)[0] for k in attempted}
    direct = {}
    cases = []
    for p in data["panels"]:
        q = p["id"]
        case = dict(id=q, exploratory=p["exploratory"])
        for route in ROUTES:
            levels = []
            for row in p[route]:
                level = marks[q, row["span"]]["support"]
                levels.append(level)
                if level == "direct":
                    doc = f"g{row['app']}-r{row['sha256'][:14]}"
                    key = doc + "-" + row["span"][:10]
                    direct[q, key] = (
                        "same_passage"
                        if key in attempted
                        else "different_passage"
                        if doc in docs
                        else "unread_review"
                    )
            case[route] = max(levels, key=LABELS.index)
        cases.append(case)
    return dict(
        mapping=file_hash(MAPPING),
        ratings=file_hash(JUDGMENTS),
        readings=len(marks),
        windows=sum(c["passages"] for c in data["counts"].values()),
        documents=sum(c["documents"] for c in data["counts"].values()),
        all=totals(cases),
        exploratory=totals([c for c in cases if c["exploratory"]]),
        other=totals([c for c in cases if not c["exploratory"]]),
        direct_windows=[
            dict(id=q, key=key, history=history) for (q, key), history in sorted(direct.items())
        ],
        cases=cases,
    )


def earlier_passages(report):
    """Resolve each direct hit and the earlier extraction against a private saved review."""
    data = read(MAPPING)
    old = {
        r["key"].rsplit("-", 1)[0]: r["key"]
        for r in tsv(PUBLIC / "decisions.tsv")
        if r["sample"].startswith("en-")
    }
    queries = {q["id"]: q["genre"] for q in questions()}
    offsets = []
    for record in report["direct_windows"]:
        label = record["id"]
        stem = record["key"].rsplit("-", 1)[0]
        panel = next(p for p in data["panels"] if p["id"] == label)
        row = next(
            r
            for route in ROUTES
            for r in panel[route]
            if record["key"] == f"g{r['app']}-r{r['sha256'][:14]}-{r['span'][:10]}"
        )
        with opened(queries[label]) as (db, _):
            bounds = {
                (digest(t), i, i + len(t.encode()))
                for t, i in db.execute(
                    "SELECT text,start FROM passages WHERE app=? AND sha=?",
                    (row["app"], bytes.fromhex(row["sha256"])),
                )
            }
        require((row["span"], row["start"], row["end"]) in bounds, "New interval changed")
        prior_key = old[stem]
        original = [r for r in bounds if r[0].startswith(prior_key.split("-")[-1])]
        require(len(original) == 1, "Earlier interval ambiguous")
        span, start, end = original[0]
        offsets.append(
            dict(
                id=label,
                key=record["key"],
                previous=prior_key,
                old_span=span,
                old_start=start,
                old_end=end,
                new_start=row["start"],
                new_end=row["end"],
                overlap=max(start, row["start"]) < min(end, row["end"]),
            )
        )
    return offsets


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true", help="Record a first reading after masking")
    cli.add_argument(
        "--offsets", action="store_true", help="Verify byte ranges using the private indexes"
    )
    args = cli.parse_args()
    report = score()
    if args.write:
        write(OUTPUT, report)
    require(report == read(OUTPUT), "Score changed")
    if args.offsets:
        check = earlier_passages(report)
        if not OFFSETS.exists():
            write(OFFSETS, check)
        require(check == read(OFFSETS), "Review offsets changed")
    print({k: v for k, v in report.items() if k not in ("cases", "direct_windows")})


if __name__ == "__main__":
    main()
