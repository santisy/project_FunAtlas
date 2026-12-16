"""Reconstruct paired source judgments without publishing passages or reader comments."""

import argparse
import re
from collections import Counter
from pathlib import Path

from research.evidence_loop.score import paired
from research.label_recovery.panel import check

from . import index_report, public_audit, review_census, work
from . import window_draw as draw
from .queue import file_hash
from .receipts import canonical, digest
from .run import read_lines

VOTES = draw.AUDITS / "window-votes.tsv"
RESULT = draw.AUDITS / "window-audit.json"
REPORT = Path("docs/v05/data/window-study.md")
ENDPOINTS = ("action", "response")
HEADER = ("pair", "game", "language", "group", *(s + "_" + r for s in draw.SIDES for r in "ab"))


def flags(value):
    check(value in {"00", "10", "11"}, "A response requires an action")
    return value


def grades(data, ids):
    rows = public_audit.parse_table(data, ("id", *ENDPOINTS, "reason"))
    check(list(rows) == ids, "Missing or reordered passage grades")
    for row in rows.values():
        check(3 <= len(row["reason"].split()) <= 10, "Invalid grade reason")
    return {k: flags(r["action"] + r["response"]) for k, r in rows.items()}


def collect():
    proof = index_report.read_json(draw.DRAW)
    work.check_file(draw.MAP)
    check(file_hash(draw.MAP) == proof["mapping"], "Changed window pairs")
    cases = draw.alternate_windows._json(draw.MAP)
    votes, hashes, panels = {}, {}, {}
    for name in ("window-1", "window-2"):
        path = draw.ROOT / "audit" / name / "packet.jsonl"
        work.check_file(path)
        ids = [r["id"] for r in read_lines(path)]
        check(
            len(ids) == len(set(ids)) == 2 * draw.SIZE
            and proof["packets"][name] == dict(count=len(ids), sha256=file_hash(path))
            and not set(ids).intersection(votes),
            "Changed or overlapping source packets",
        )
        readers = []
        for role in ("a", "b"):
            table = path.parent / (role + ".tsv")
            work.check_file(table)
            check(table.stat().st_nlink == 1, "Indirect verdict file")
            raw = table.read_bytes()
            readers.append(grades(raw, ids))
            hashes[f"{name}-{role}"] = digest(raw)
        for key in ids:
            votes[key] = tuple(r[key] for r in readers)
            panels[key] = name

    selected = [case[s] for case in cases for s in draw.SIDES]
    check(
        len(selected) == len(set(selected)) == len(votes) and set(selected) == votes.keys(),
        "Incomplete window pairs",
    )
    assignments = Counter()
    lines = ["\t".join(HEADER)]
    for case in cases:
        first, second = (case[s] for s in draw.SIDES)
        check(panels[first] != panels[second], "Pair visible to same reader")
        assignments[case["group"], panels[first]] += 1
        game = draw.rank("game", str(case["app"]))[:16]
        lines.append(
            "\t".join(
                (case["pair"], game, case["language"], case["group"], *votes[first], *votes[second])
            )
        )
    check(
        len(assignments) == 4 and set(assignments.values()) == {draw.SIZE // 2},
        "Unbalanced assignment",
    )
    return ("\n".join(lines) + "\n").encode(), hashes


def compare(rows, endpoint):
    outcome, split = {}, {}
    idx = ENDPOINTS.index(endpoint)
    for side in draw.SIDES:
        labels = {
            k: tuple(flags(row[side + "_" + role])[idx] == "1" for role in "ab")
            for k, row in rows.items()
        }
        outcome[side] = {k: all(pair) for k, pair in labels.items()}
        split[side] = sum(a != b for a, b in labels.values())
    score = paired(*(outcome[s] for s in draw.SIDES))
    for key in ("gains", "losses"):
        score[key] = len(score[key])
    return dict(**score, split=split)


def summarize(raw, size=draw.SIZE):
    rows = public_audit.parse_table(raw, HEADER, "pair")
    check(
        Counter(r["group"] for r in rows.values()) == {g: size for g in draw.GROUPS}
        and all(
            re.fullmatch(r"[a-f0-9]{16}", uid)
            and re.fullmatch(r"[a-f0-9]{16}", r["game"])
            and r["language"] in {"english", "schinese"}
            for uid, r in rows.items()
        ),
        "Invalid sample composition",
    )
    groups = {}
    for name in draw.GROUPS:
        subset = {k: r for k, r in rows.items() if r["group"] == name}
        response = compare(subset, "response")
        groups[name] = dict(
            n=len(subset),
            games=len({v["game"] for v in subset.values()}),
            languages=dict(Counter(v["language"] for v in subset.values())),
            action=compare(subset, "action"),
            response=response,
            follow_up=response["gains"] >= 10 and response["net"] > 0,
        )
    return groups


def report(result):
    proof = index_report.read_json(draw.DRAW)
    rows = []
    eligible = []
    passed = []
    for group, label in zip(
        draw.GROUPS, ("Action and connective cues", "Other first-person alternatives"), strict=True
    ):
        item = result["groups"][group]
        if item["follow_up"]:
            passed.append(label.lower())
        eligible.append(
            f"| {label} | {proof['eligible'][group]:,} | {item['n']} | {item['games']} | {item['languages'].get('english', 0)} | {item['languages'].get('schinese', 0)} |"
        )
        for ep in reversed(ENDPOINTS):
            r = item[ep]
            rows.append(
                f"| {label} | {ep.capitalize()} | {r['both']} | {r['losses']} | {r['gains']} | {r['neither']} | {r['split']['original']} / {r['split']['additional']} | {r['p_exact_two_sided']:.4g} |"
            )
    decision = (
        "An independent follow-up qualified for " + " and ".join(passed) + "."
        if passed
        else "Neither group reached the threshold for another extraction study."
    )
    return f"""# Does the choice of passage hide player decisions?

A review can mention the rules in one paragraph and describe what the
player did elsewhere. We compared two non-overlapping passages from
each of {sum(proof["sampled"].values())} reviews. **{decision}**
This diagnostic adds no notes to search.

## What did the readers find?

A **response** requires a reported action linked explicitly to a specific
gameplay constraint. An **action** alone need not explain the situation.
Both readers must agree to count a positive. The first four count columns
partition each sample. A split counts a disagreement on one side.

| Alternative passage | Measure | Both passages | Original only | Second only | Neither | Splits, original / second | Exact p |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
{chr(10).join(rows)}

The [plan](../../../research/data_recovery/window-plan.md) required at least
ten responses in the second passage alone and more gains than losses within
a group. Passing that test permits a separate trial on fresh documents.
It never permits publication here. Each p value is a two-sided exact sign
test on gains and losses. Tests are descriptive. Repeated games, related
AI readers and multiple endpoints limit interpretation.

## Which reviews could we compare?

We started with {proof["unassigned"]:,} unused documents whose selected
passage had no first-person marker. A second window had to contain one.
We verified the original screening receipt and both source positions,
excluded previously selected passages and applied the safety rules.
The richer group required a possible action word and a connective within
the same alternative passage. Neither word guarantees an actual choice.

| Alternative | Eligible reviews | Sample | Games in sample | English | Simplified Chinese |
| --- | ---: | ---: | ---: | ---: | ---: |
{chr(10).join(eligible)}

Each [reader](../../../research/data_recovery/rubrics/window.md) saw only
one passage per review. Four isolated AI readers worked in two pairs.
They had no game metadata, earlier grades or model proposals. The original
and second windows can discuss different events. A positive on both sides
does not imply agreement about which event. These targeted samples cannot
estimate how often players behave this way.

[Sample and packet hashes](../../../research/data_recovery/audits/window-draw.json) ·
[Paired votes](../../../research/data_recovery/audits/window-votes.tsv) ·
[Results](../../../research/data_recovery/audits/window-audit.json)

Run `python -m research.data_recovery.window_audit` in the checkout to recompute
the table from public votes offline. The private replay also requires the
source archive, screen receipts, reader packets and original grade files.
"""


def run(*, private=False, write=False):
    check(not write or private, "Private replay required to issue results")
    proof = index_report.read_json(draw.DRAW)
    check(
        all(
            proof[k] == file_hash(p)
            for k, p in (
                ("code", Path(draw.__file__)),
                ("plan", draw.PLAN),
                ("rubric", draw.RUBRIC),
                ("frame", draw.expansion.PUBLIC / "coverage.json"),
                ("earlier", draw.older_queue.PUBLIC),
                ("alternate", draw.alternate_windows.PUBLIC),
            )
        )
        and proof["sampled"] == dict.fromkeys(draw.GROUPS, draw.SIZE),
        "Changed window study inputs",
    )
    if private:
        raw, hashes = collect()
    else:
        raw = VOTES.read_bytes()
        hashes = index_report.read_json(RESULT)["readers"]
    check(
        set(hashes) == {f"window-{p}-{r}" for p in (1, 2) for r in "ab"}
        and len(set(hashes.values())) == 4
        and all(re.fullmatch(r"[a-f0-9]{64}", v) for v in hashes.values()),
        "Missing independent verdicts",
    )
    result = dict(
        draw=file_hash(draw.DRAW), votes=digest(raw), readers=hashes, groups=summarize(raw)
    )
    for path, content in (
        (VOTES, raw),
        (RESULT, canonical(result) + b"\n"),
        (REPORT, report(result).encode()),
    ):
        review_census.freeze(path, content, write)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private", action="store_true")
    parser.add_argument("--write", action="store_true")
    print(run(**vars(parser.parse_args()))["groups"])
