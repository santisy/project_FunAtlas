"""Compare total token charges and costs per doubly endorsed record, including false rejections."""

import argparse
import csv
import io
import json

from research.label_recovery.panel import same_or_new

from .audit_table import by_group, validated_votes
from .cost_ablation import CONTROL, REPORT, inputs, packets, selected, summary
from .decision_pass import load
from .filter_draw import PUBLIC
from .queue import file_hash
from .receipts import canonical
from .run import read_lines

RATINGS = PUBLIC / "matched-votes.tsv"
SEAL = PUBLIC / "matched-votes.json"
OUTPUT = PUBLIC / "matched-quality.json"
HEAD = ["id", *[r + "_" + q for r in ("a", "b") for q in ("support", "useful", "fields")]]


def export():
    packets()
    votes = {}
    seals = {}
    for name in ("cost-1", "cost-2"):
        _, group, seals[name] = validated_votes(name)
        if votes.keys() & group.keys():
            raise ValueError("Overlapping grade sets")
        votes.update(group)
    buff = io.StringIO()
    writer = csv.writer(buff, delimiter="\t", lineterminator="\n")
    writer.writerow(HEAD)
    for s, r in zip(load("confirm"), read_lines(CONTROL), strict=True):
        if "checked" in r:
            a, b = votes.pop(s["key"])
            writer.writerow([s["id"], *a[:3], *b[:3]])
    if votes:
        raise ValueError("Unmatched interpretation")
    same_or_new(RATINGS, buff.getvalue().encode())
    same_or_new(
        SEAL,
        canonical(dict(inputs=seals, table=file_hash(RATINGS), cost=file_hash(REPORT))) + b"\n",
    )


def parse(data, expected):
    reader = csv.DictReader(io.StringIO(data.decode()), delimiter="\t", strict=True)
    if reader.fieldnames != HEAD:
        raise ValueError("Bad rating header")
    out = {}
    for r in reader:
        if r["id"] in out or None in r or any(r[k] not in ("1", "0") for k in HEAD[1:]):
            raise ValueError("Invalid rating")

        def vote(person, entry=r):
            a, b, c = (int(entry[person + "_" + q]) for q in ("support", "useful", "fields"))
            return a, b, c, a * b, a * b * c

        out[r["id"]] = vote("a"), vote("b")
    if not out or list(out) != expected:
        raise ValueError("Votes do not match candidates")
    return out


def endorsed(votes, dimension=4):
    return {k: all(a[dimension] for a in v) for k, v in votes.items()}


def summarize(rows, votes):
    groups = {}
    marks = endorsed(votes)
    for key, arm in summary(rows, marks).items():
        route, _, index = key.partition("-")
        all_ids = [r["id"] for r in rows if r["flash_pass"]]
        ids = [
            r["id"]
            for r in rows
            if selected(r, route) and r["flash_pass"] and (not index or r["index_pass"])
        ]
        table = by_group(ids, votes)
        count = table["all_three"]["both_yes"]
        if count != arm["counts"].get("endorsed", 0) or len(ids) != arm["counts"]["candidates"]:
            raise ValueError("Inconsistent decision totals")
        groups[key] = {
            "voted": table,
            "endorsed_lost": sum(1 for k in all_ids if marks[k]) - count,
            "cost_per_endorsement": {
                k: round(v / count, 7) if count else None
                for k, v in arm["combined_cny_scenario"].items()
            },
            "cost_per_supported_useful": {
                k: round(v / table["supported_and_useful"]["both_yes"], 7)
                if table["supported_and_useful"]["both_yes"]
                else None
                for k, v in arm["combined_cny_scenario"].items()
            },
        }
    return groups


def report():
    rows = list(inputs())
    hashes = json.loads(SEAL.read_bytes())
    if hashes["table"] != file_hash(RATINGS) or hashes["cost"] != file_hash(REPORT):
        raise ValueError("Changed votes or costs")
    votes = parse(RATINGS.read_bytes(), [r["id"] for r in rows if r["flash_pass"]])
    result = {"inputs": file_hash(SEAL), "all": summarize(rows, votes)}
    for name in ("selected", "outside"):
        result[name] = summarize([r for r in rows if r["group"] == name], votes)
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--private", action="store_true")
    if cli.parse_args().private:
        export()
    result = report()
    same_or_new(OUTPUT, canonical(result) + b"\n")
    for k, r in result["all"].items():
        print(
            k,
            r["voted"]["all_three"]["n"],
            r["voted"]["supported_and_useful"]["both_yes"],
            r["voted"]["all_three"]["both_yes"],
            r["cost_per_endorsement"],
        )
