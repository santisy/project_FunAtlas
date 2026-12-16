"""Audit player actions without exposing passages, personal details or reviewer explanations."""

import argparse
import re
from collections import Counter
from pathlib import Path

from research.label_recovery.panel import check
from research.label_recovery.readers import concordance
from scripts.studio.field.decision_ledger import Ledger

from . import (
    audit_table,
    breadth,
    expansion,
    index_report,
    public_audit,
    review_census,
    transport,
    work,
)
from . import player_action as study
from .claim_report import AUDITS
from .queue import file_hash
from .receipts import Cache, canonical, digest
from .restore import ROOT

DIMENSIONS = ("action", "linked", "feeling")
HEADER = (
    "id",
    "population",
    "stratum",
    "language",
    "draft",
    "decision",
    *(f"{role}_{k}" for role in ("a", "b") for k in DIMENSIONS),
)
VOTES = AUDITS / "player-action-votes.tsv"
RESULT = AUDITS / "player-action-results.json"


def flags(bits):
    check(
        len(bits) == 3 and set(bits) <= {"1", "0"} and bits[1] <= bits[0], "Invalid action grades"
    )
    return tuple(map(int, bits))


def grade(raw, ids):
    data = public_audit.parse_table(raw, ("id", *DIMENSIONS, "reason"))
    check(list(data) == ids, "Missing or misordered action verdicts")
    return {k: flags([r[d] for d in DIMENSIONS]) for k, r in data.items()}


def read_votes(packets):
    votes = {}
    hashes = {}
    for name, packet in packets.items():
        ids = [r["id"] for r in packet]
        answers = []
        for role in ("a", "b"):
            path = ROOT / "audit" / name / (role + ".tsv")
            work.check_file(path)
            raw = path.read_bytes()
            hashes[name + "-" + role] = digest(raw)
            answers.append(grade(raw, ids))
        for k in ids:
            check(k not in votes, "Repeated player example")
            votes[k] = tuple(a[k] for a in answers)
    return votes, hashes


def replay():
    """Replay the original screen and all writer decisions for the 216 priority cases."""
    selected, packets, _ = study.draw()
    refs, results, proof = breadth.fetch("coverage", (("priority", 0, None),), replay=False)
    decisions = {r["key"]: r for r in results}
    ledger = transport.ReservedDecision(Ledger())
    cache = transport.ReservedFlash(Cache())
    counts = Counter()
    checked = Counter()
    check(len(refs) == len(decisions) == 43260, "Incomplete main cohort")
    for record in results:
        label = record.get("proposal", {}).get("mode", "none")
        counts[label] += 1
        if "checked" in record:
            checked[label] += 1
    votes, hashes = read_votes(packets)
    rows = ["\t".join(HEADER)]
    for uid, (pool, tag, ref) in selected.items():
        if pool == "priority":
            row = decisions[ref["item"]]
            check(row == transport.assess(ledger, None, cache, ref), "Changed writer outcome")
            outcome = row["outcome"]
            draft = row.get("proposal", {}).get("mode", "no-" + row["draft"])
        else:
            check(ref["item"] not in decisions, "Retained passage overlaps writer sample")
            draft = outcome = "outside"
        rows.append(
            "\t".join(
                [
                    uid,
                    pool,
                    tag,
                    ref["language"],
                    draft,
                    outcome,
                    *[str(v) for r in votes[uid] for v in r],
                ]
            )
        )
    return ("\n".join(rows) + "\n").encode(), dict(
        readers=hashes,
        coverage=digest(canonical(proof)),
        drafts=dict(counts),
        supported=dict(checked),
    )


def statistics(rows):
    counts = {}
    for field in DIMENSIONS:
        observations = [(r["a_" + field], r["b_" + field]) for r in rows]
        c = concordance([(int(a), int(b)) for a, b in observations])
        counts[field] = dict(c, both_interval95=audit_table.interval(c["both_yes"], c["n"]))
    actions = [r for r in rows if r["a_linked"] == r["b_linked"] == "1"]
    counts["linked_draft"] = dict(Counter(r["draft"] for r in actions))
    counts["linked_decision"] = dict(Counter(r["decision"] for r in actions))
    return counts


def evaluate(raw, bindings):
    frame = index_report.read_json(study.SEAL)
    rows = public_audit.parse_table(raw, HEADER)
    check(
        frame["code"] == file_hash(Path(study.__file__))
        and frame["plan"] == file_hash(study.PLAN)
        and frame["frame"] == file_hash(expansion.PUBLIC / "coverage.json")
        and len(rows) == sum(d["count"] for d in frame["packets"].values()) == 432
        and list(rows) == sorted(rows, key=lambda k: study.rank("shuffle", k))
        and all(re.fullmatch("[0-9a-f]{16}", k) for k in rows)
        and set(bindings["readers"])
        == {p + "-" + letter for p in frame["packets"] for letter in "ab"}
        and all(
            re.fullmatch("[0-9a-f]{64}", v)
            for v in [bindings["coverage"], *bindings["readers"].values()]
        )
        and sum(bindings["drafts"].values()) == sum(frame["sizes"]["priority"].values())
        and all(0 <= v <= bindings["drafts"][k] for k, v in bindings["supported"].items()),
        "Study binding drift",
    )
    for row in rows.values():
        for role in "ab":
            flags([row[role + "_" + d] for d in DIMENSIONS])
        outside = row["population"] == "retained"
        check(
            row["population"] in study.POOLS
            and row["stratum"] in study.STRATA
            and row["language"] in {"english", "schinese"}
            and outside == (row["draft"] == "outside") == (row["decision"] == "outside")
            and (
                outside
                or row["draft"] in {"rule", "opinion", "played", "wish"}
                or re.fullmatch("no-[a-z-]+", row["draft"])
            )
            and re.fullmatch("[a-z-]+", row["decision"]),
            "Invalid disposition",
        )
    groups = {}
    for pool in study.POOLS:
        cells = {}
        weights = frame["sizes"][pool]
        for tag in study.STRATA:
            group = [r for r in rows.values() if r["population"] == pool and r["stratum"] == tag]
            check(
                study.PER_CELL == len(group) == frame["selected"][pool][tag] <= weights[tag],
                "Missing stratum",
            )
            cells[tag] = statistics(group)
        expected = {
            k: round(
                sum(cells[s][k]["both_yes"] * weights[s] / study.PER_CELL for s in study.STRATA)
                / sum(weights.values()),
                6,
            )
            for k in DIMENSIONS
        }
        groups[pool] = dict(cells=cells, weighted=expected)
    return dict(
        method=file_hash(Path(__file__)),
        selection=file_hash(study.SEAL),
        bindings=bindings,
        votes=digest(raw),
        groups=groups,
    )


def public():
    result = index_report.read_json(RESULT)
    check(
        not VOTES.is_symlink() and result == evaluate(VOTES.read_bytes(), result["bindings"]),
        "Changed masked action results",
    )
    return result


def run(*, write=False, verify=False):
    if not verify:
        raw, bindings = replay()
        result = evaluate(raw, bindings)
        review_census.freeze(VOTES, raw, write)
        review_census.freeze(RESULT, canonical(result) + b"\n", write)
    report = public()
    print({k: v["weighted"] for k, v in report["groups"].items()}, report["bindings"]["drafts"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    options = cli.add_mutually_exclusive_group()
    options.add_argument("--write", action="store_true")
    options.add_argument("--verify", action="store_true")
    run(**vars(cli.parse_args()))
