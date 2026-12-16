"""Supplement the fixed primary analysis with a second reader and a public replay."""

import argparse
import csv
import io
import json
import re
from collections import Counter
from math import sqrt
from statistics import NormalDist

from .panel import (
    AUDIT,
    HERE,
    PRIVATE,
    PROTOCOL,
    catalog,
    check,
    digest,
    draw,
    jsonl,
    load,
    order,
    same_or_new,
    tsv,
)
from .population import LINKAGE, PANEL, editions, linkage_check, make_seal, public_json, table
from .score import ENDPOINTS, SEAL, parse_ratings, summaries

PRIMARY = "0ebfc5f986cdd163cee26321f4e6d62a787891fc839b8bd84bd0d838e6b63b00"
SECONDARY = "af69656cb18290faf9dfb4b81aef09114b98b78fb58095dadc66bdfde92cbf3f"
READINGS = (("ratings.tsv", PRIMARY), ("reader-b.tsv", SECONDARY))


def words(text):
    return tuple(re.findall("[a-z]+", text.casefold()))


def phrases(text, n):
    tokens = words(text)
    return {tokens[i : i + n] for i in range(len(tokens) - n + 1)}


def safe_note(note, source, title, blocked):
    """Conservative all-or-nothing release of English rationale text."""
    if (
        not re.fullmatch(r"[A-Za-z][a-z .,\-]{0,199}", note)
        or re.search(
            r"[a-z]\.[a-z]|\b(?:id|name|username|discord|http|www|email|address|profile|account|token|password|steam)\b",
            note,
            re.I,
        )
        or (title and title in phrases(note, len(title)))
        or phrases(note, 3) & blocked
    ):
        return False
    # Check even the initial word and lower-case renderings of possible names.
    native_words = set(re.findall("[A-Za-z]+", source))
    names = {
        x.lower()
        for x in re.findall(r"(?<![.?!])\s([A-Z][a-zA-Z]+)", source)
        if x.lower() not in native_words
    } - {"one"}
    return not set(words(note)) & names


def private_release(pairs, ids):
    """Validate the pre-unmasking files and copy only safe ratings and notes."""
    check(
        digest((PRIVATE / "panel.jsonl").read_bytes()) == PANEL
        and digest((PRIVATE / "linkage.jsonl").read_bytes()) == LINKAGE,
        "Private panel changed",
    )
    links = list(jsonl(PRIVATE / "linkage.jsonl"))
    linkage_check(links, pairs)
    panel = {r["id"]: r for r in jsonl(PRIVATE / "panel.jsonl")}
    check(panel.keys() == ids, "Incomplete private panel")
    games = {int(g["app"]): words(g["title"]) for g in tsv(AUDIT / "by-game.tsv")}
    titles = {r["id"]: games[r["app"]] for r in links}
    texts = {k: r["passage"] + " " + r["statement"] for k, r in panel.items()}
    blocked = set().union(*(phrases(t, 3) for t in texts.values()))
    for name, expected_hash in READINGS:
        raw = (PRIVATE / name).read_bytes()
        check(digest(raw) == expected_hash, "Unsealed private reader file")
        before = parse_ratings(raw, ids)
        rows = []
        for r in csv.DictReader(io.StringIO(raw.decode()), delimiter="\t"):
            key, note = r["id"], r["note"]
            rows.append(
                dict(
                    id=key,
                    support=r["support"],
                    useful=r["useful"],
                    note=note if safe_note(note, texts[key], titles[key], blocked) else "",
                )
            )
        payload = table(sorted(rows, key=lambda x: order("shuffle", x["id"])))
        check(parse_ratings(payload, ids) == before, "Privacy screen changed a rating")
        same_or_new(HERE / name, payload, 0o644)


def concordance(values):
    """Compute binary Cohen's kappa and preserve the full two-by-two table."""
    c = Counter(values)
    n = sum(c.values())
    check(n and c.keys() <= {(0, 0), (0, 1), (1, 0), (1, 1)}, "Bad agreement input")
    a, b = c[1, 1] + c[1, 0], c[1, 1] + c[0, 1]
    observed = c[1, 1] + c[0, 0]
    expected = a * b + (n - a) * (n - b)
    kappa = None if expected == n * n else round((n * observed - expected) / (n * n - expected), 6)
    return dict(
        n=n,
        both_yes=c[1, 1],
        primary_only=c[1, 0],
        secondary_only=c[0, 1],
        both_no=c[0, 0],
        agree=observed,
        agreement=round(observed / n, 6),
        kappa=kappa,
    )


def difference_scale(main):
    """Descriptive normal interval for the mean of the paired binary differences."""
    n = main["n"]
    up, down = main["case_only"], main["control_only"]
    check(n > 1 and up + down <= n, "No pairs for uncertainty calculation")
    mean = (up - down) / n
    se = sqrt(max(0, up + down - n * mean**2) / (n * (n - 1)))
    width = NormalDist().inv_cdf(0.975) * se
    return [round(100 * (mean - width), 3), round(100 * (mean + width), 3)]


def compare(pairs, first, second):
    selected = {
        "all": [r for pair in pairs for r in pair],
        "unresolved": [a for a, _ in pairs],
        "published": [b for _, b in pairs],
        "topic_unresolved": [a for a, _ in pairs if a.reason == "topic"],
        "topic_controls": [b for a, b in pairs if a.reason == "topic"],
        "light_unresolved": [a for a, _ in pairs if a.plan == "light"],
        "light_controls": [b for a, b in pairs if a.plan == "light"],
    }
    by_group = {}
    for group, rows in selected.items():
        ids = [order("id", row.key)[0][:16] for row in rows]
        by_group[group] = {
            endpoint: concordance((first[key][i], second[key][i]) for key in ids)
            for i, endpoint in enumerate(ENDPOINTS)
        }
    return by_group


def depth_readings(pairs, baseline, first, second):
    """Post hoc diagnostic for the first and second Steam review in a game."""
    groups = {}
    for case, _ in pairs:
        token = order("id", case.key)[0][:16]
        depth = ("zero", "one", "multiple")[min(2, baseline[case.app])]
        subsets = ["all"]
        if case.reason == "topic":
            subsets.append("topic")
        if case.plan == "light":
            subsets.append("light")
        for subset in subsets:
            groups.setdefault((subset, depth), []).append((first[token][0], second[token][0]))
    return [
        dict(subset=subset, prior_documents=depth, **concordance(values))
        for (subset, depth), values in sorted(groups.items())
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--screen-private", action="store_true", help="Require the sealed private material"
    )
    args = parser.parse_args()
    check(
        digest((HERE / "protocol.md").read_bytes()) == PROTOCOL
        and digest((HERE / "seal.json").read_bytes()) == SEAL,
        "Changed registration or seal",
    )
    games, masks, pool, _ = load(catalog())
    files = {name: (HERE / name).read_bytes() for name in ("depth.tsv", "population.tsv")}
    check(digest(make_seal(files, pool, masks)) == SEAL, "Sampling inputs changed")
    pairs = draw(pool.values())
    ids = {order("id", r.key)[0][:16] for pair in pairs for r in pair}
    check(len(ids) == 120, "Duplicate reader IDs")
    if args.screen_private:
        private_release(pairs, ids)
    ratings, intervals, releases = [], {}, {}
    for (name, raw_hash), prefix in zip(READINGS, ("", "reader-b-"), strict=True):
        raw = (HERE / name).read_bytes()
        scores = parse_ratings(raw, ids)
        ratings.append(scores)
        releases[name] = dict(
            sha256=digest(raw), notes_retained=sum(bool(r["note"]) for r in tsv(HERE / name))
        )
        report, detail = summaries(pairs, scores)
        intervals[name] = difference_scale(report["supported_and_useful"])
        output = public_json(
            dict(
                endpoints=report,
                private_ratings_sha256=raw_hash,
                sampling_seal_sha256=SEAL,
                breakdown_sha256=digest(detail),
            )
        )
        for filename, data in (("results.json", output), ("breakdown.tsv", detail)):
            if prefix:
                same_or_new(HERE / (prefix + filename), data, 0o644)
            else:
                check((HERE / filename).read_bytes() == data, "Primary results changed")
    agreement = public_json(
        dict(
            public_ratings=releases,
            agreement=compare(pairs, *ratings),
            paired_difference_normal95_pp=intervals,
        )
    )
    same_or_new(HERE / "agreement.json", agreement, 0o644)
    baseline = dict(editions(games, masks))["plus-two-updates"]
    depth = table(depth_readings(pairs, baseline, *ratings))
    same_or_new(HERE / "depth-readings.tsv", depth, 0o644)
    print(json.dumps(dict(agreement_sha256=digest(agreement), releases=releases)))


if __name__ == "__main__":
    main()
