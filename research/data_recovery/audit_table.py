"""Summarize masked source readings with separate coverage, support and field scores."""

from collections import Counter, defaultdict
from math import sqrt
from statistics import NormalDist

from research.label_recovery.panel import check, same_or_new

from .claim_report import AUDITS, ENDPOINTS, agreement, ratings
from .decision_pass import PRIVATE
from .queue import file_hash
from .receipts import canonical, digest
from .restore import ROOT
from .run import read_lines


def interval(success, n):
    """Descriptive Wilson score interval for one binary outcome on one row."""
    if type(n) is not int or type(success) is not int or not 0 <= success <= n or n == 0:
        raise ValueError("Invalid binomial count")
    p = success / n
    z = NormalDist().inv_cdf(0.975)
    d = 1 + z**2 / n
    center = (p + z**2 / (2 * n)) / d
    offset = z * sqrt((p * (1 - p) + z**2 / (4 * n)) / n) / d
    return [round(max(0, center - offset), 5), round(min(1, center + offset), 5)]


def validated_votes(name):
    """Check the packet and exact rating order. Reason text stays private."""
    from scripts.studio.field.decision_ledger import decode

    base = ROOT / "audit" / name
    audit_path = AUDITS / (name + ".json")
    seal = decode(audit_path.read_bytes())
    for label in ("mapping", "packet"):
        check(file_hash(base / (label + ".jsonl")) == seal[label], "Packet drift")
    check(file_hash(AUDITS.parent / "claim_audit.py") == seal["code"], "Packet method changed")
    for filename, sha in seal["parents"].items():
        folder = AUDITS if filename.endswith(".json") else PRIVATE
        check(file_hash(folder / filename) == sha, "Audit input changed")
    keys = list(read_lines(base / "mapping.jsonl"))
    check(Counter(r["group"] for r in keys) == seal["counts"], "Wrong group sizes")
    ids = [r["id"] for r in read_lines(base / "packet.jsonl")]
    check(
        len(set(ids)) == len(ids) == len(keys) == len({r["key"] for r in keys}), "Duplicate review"
    )
    for row in keys:
        check(
            row["id"] == digest(f"FunAtlas/audit/{name}/blind/{row['key']}".encode())[:16],
            "Mask mismatch",
        )
    check(set(ids) == {r["id"] for r in keys}, "Unmatched reading")
    readers = []
    signatures = {"packet_seal": file_hash(audit_path)}
    for reader in ("a", "b"):
        raw = (base / (reader + ".tsv")).read_bytes()
        signatures[reader] = digest(raw)
        reading = ratings(raw, ids)
        check(list(reading) == ids, "Different reader order")
        readers.append(reading)
    votes = {r["key"]: tuple(reader[r["id"]] for reader in readers) for r in keys}
    return keys, votes, signatures


def test_rule(results):
    core = results["supported_and_useful"]
    complete = results["all_three"]
    n = core["n"]
    return (
        n == complete["n"]
        and n >= 80
        and core["both_yes"] * 100 >= 90 * n
        and complete["both_yes"] * 100 >= 85 * n
    )


def by_group(keys, votes):
    table = agreement(keys, votes)
    for row in table.values():
        row["both_interval95"] = interval(row["both_yes"], row["n"])
    return table


def export(name, inputs, outputs):
    """Re-run the workflow offline before calling this function to verify model traces."""
    masks, votes, seals = validated_votes(name)
    index = {m["key"]: m for m in masks}
    groups = defaultdict(list)
    columns = [
        "id",
        "group",
        "origin",
        "genre",
        "language",
        "outcome",
        "mode",
        "topic",
        "a_support",
        "a_useful",
        "a_fields",
        "b_support",
        "b_useful",
        "b_fields",
    ]
    lines = ["\t".join(columns)]
    counts = Counter()
    strata = defaultdict(Counter)
    ranked = defaultdict(list)
    for ref, r in zip(inputs, outputs, strict=True):
        check(ref["item"] == r["key"] and ref["request"] == r["screen"], "Trace source changed")
        outcome = r["outcome"]
        counts[outcome] += 1
        passed = "checked" in r
        check(
            (outcome == "supported") == passed and (not passed or "proposal" in r),
            "Invalid decision",
        )
        if "proposal" in r:
            ranked["passed" if passed else "held"].append(r["key"])
        attrs = [ref["pool"], ref["genre"], ref["language"]]
        for group in ["all", *attrs]:
            strata[group].update(
                drawn=1,
                proposed=int("proposal" in r),
                checked=int("independent" in r),
                reviewed=int("final_request" in r),
                passed=int(passed),
            )
        if r["key"] not in index:
            continue
        m = index.pop(r["key"])
        label = m["group"]
        check(label == ("passed" if passed else "held"), "Incorrect masking")
        groups[label].append(r["key"])
        card = r["checked"] if passed else r["proposal"]
        a, b = votes[r["key"]]
        values = [
            m["id"],
            label,
            *attrs,
            outcome,
            card["mode"],
            ",".join(card["topics"]),
            *a[:3],
            *b[:3],
        ]
        check(
            all(
                str(x).isascii() and str(x)[0].isalnum() and str(x).replace("-", "").isalnum()
                for x in values
            ),
            "Invalid public field",
        )
        lines.append("\t".join(map(str, values)))
    check(not index and set(groups) == {"passed", "held"}, "Unmatched cases")
    for label, group in groups.items():
        ordered = sorted(
            ranked[label], key=lambda k: digest(f"FunAtlas/audit/{name}/draw/{k}".encode())
        )
        # The job traverses source order. The masked manifest traverses draw order.
        drawn = [m["key"] for m in masks if m["group"] == label]
        check(drawn == ordered[: len(group)] and set(group) == set(drawn), "Biased draw")
    summary = {k: by_group(v, votes) for k, v in groups.items()}
    table = ("\n".join([lines[0], *sorted(lines[1:])]) + "\n").encode()
    result = {
        "sha256": {**seals, "ratings": digest(table)},
        "groups": dict(strata),
        "outcome": dict(counts),
        "agreement": summary,
        "qualified": test_rule(summary["passed"]),
        "questions": ENDPOINTS,
    }
    same_or_new(AUDITS / (name + "-ratings.tsv"), table)
    same_or_new(AUDITS / (name + "-results.json"), canonical(result) + b"\n")
    return result


if __name__ == "__main__":
    from . import prospective

    rows = prospective.prepare()
    prospective.run(rows, None, 4)
    prospective.packet(rows)
    print(export("prospective", rows, read_lines(prospective.OUTPUT)))
