"""Summarize frozen blind ratings. No text, approval changes or inferred labels."""

import csv
import io
import json
from collections import Counter, defaultdict
from math import sqrt
from statistics import NormalDist

from .panel import HERE, PRIVATE, PROTOCOL, catalog, check, digest, draw, load, order, same_or_new
from .population import LINKAGE, PANEL, linkage_check, public_json, table

SEAL = "e8614ea735365203c991dc6ca815781aadf3f4585173a292d8a4a87fe6449b65"
ENDPOINTS = ("supported_and_useful", "support", "useful")


def parse_ratings(raw, expected):
    """Only consume the preregistered binary readings. Leave comments private."""
    rows = csv.DictReader(io.StringIO(raw.decode("utf-8")), delimiter="\t")
    fields = rows.fieldnames or []
    check(
        len(fields) == len(set(fields)) and {"id", "support", "useful"} <= set(fields),
        "Missing or duplicate rating columns",
    )
    ratings = {}
    for row in rows:
        key, support, useful = (row[k] for k in ("id", "support", "useful"))
        check(
            key in expected and key not in ratings and None not in row,
            "Unknown or repeated rating ID or malformed row",
        )
        check(support in {"0", "1"} and useful in {"0", "1"}, "Expected binary ratings")
        ratings[key] = (int(support == useful == "1"), int(support), int(useful))
    check(ratings.keys() == expected, "Incomplete ratings")
    return ratings


def wilson(successes, n):
    """95% Wilson score interval for a proportion, offered as a descriptive scale."""
    check(0 <= successes <= n and n > 0, "No valid denominator")
    z = NormalDist().inv_cdf(0.975)
    p = successes / n
    scale = 1 + z**2 / n
    centre = (p + z**2 / (2 * n)) / scale
    width = z * sqrt(p * (1 - p) / n + z**2 / (4 * n * n)) / scale
    return [round(max(0, centre - width), 6), round(min(1, centre + width), 6)]


def paired(values):
    """Each observation is one matched pair of binary ratings."""
    n = len(values)
    cells = Counter(values)
    check(n and cells.keys() <= {(0, 0), (0, 1), (1, 0), (1, 1)}, "Malformed pair")
    cases = cells[1, 1] + cells[1, 0]
    controls = cells[1, 1] + cells[0, 1]
    return dict(
        n=n,
        cases=cases,
        controls=controls,
        difference_pp=round(100 * (cases - controls) / n, 3),
        both=cells[1, 1],
        case_only=cells[1, 0],
        control_only=cells[0, 1],
        neither=cells[0, 0],
    )


def summaries(pairs, ratings):
    """Use case subgroups to select whole pairs, including the matching control."""
    groups = defaultdict(list)
    for case, control in pairs:
        a, b = (ratings[order("id", r.key)[0][:16]] for r in (case, control))
        for axis, value in (
            ("all", "all"),
            ("genre", case.genre),
            ("sample_plan", case.plan),
            ("source_language", case.language),
            ("topic_disagreement", "yes" if case.reason == "topic" else "no"),
            ("same_game", "yes" if case.app == control.app else "no"),
            ("same_stratum", "yes" if case.sample == control.sample else "no"),
        ):
            groups[axis, value].append((a, b))
    report, rows = {}, []
    for (axis, value), ratings_group in sorted(groups.items()):
        for i, endpoint in enumerate(ENDPOINTS):
            result = paired([(a[i], b[i]) for a, b in ratings_group])
            rows.append(dict(axis=axis, subset=value, endpoint=endpoint, **result))
            if axis == "all":
                report[endpoint] = dict(
                    **result,
                    cases_wilson95=wilson(result["cases"], result["n"]),
                    controls_wilson95=wilson(result["controls"], result["n"]),
                )
    return report, table(rows)


def main():
    check(
        digest((HERE / "seal.json").read_bytes()) == SEAL
        and digest((HERE / "protocol.md").read_bytes()) == PROTOCOL,
        "Changed public draw or protocol",
    )
    check(digest((PRIVATE / "panel.jsonl").read_bytes()) == PANEL, "Changed panel")
    raw = (PRIVATE / "ratings.tsv").read_bytes()
    links = (PRIVATE / "linkage.jsonl").read_bytes()
    check(digest(links) == LINKAGE, "Changed linkage")
    _, _, pool, _ = load(catalog())
    pairs = draw(pool.values())
    linkage_check(map(json.loads, links.splitlines()), pairs)
    expected = {order("id", r.key)[0][:16] for pair in pairs for r in pair}
    check(len(expected) == 120, "Changed number of blind IDs")
    ratings = parse_ratings(raw, expected)
    report, breakdown = summaries(pairs, ratings)
    result = public_json(
        dict(
            endpoints=report,
            private_ratings_sha256=digest(raw),
            sampling_seal_sha256=SEAL,
            breakdown_sha256=digest(breakdown),
        )
    )
    for name, data in (("breakdown.tsv", breakdown), ("results.json", result)):
        same_or_new(HERE / name, data, 0o644)
        print(name, digest(data))


if __name__ == "__main__":
    main()
