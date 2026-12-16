"""Recompute passage screening diagnostics from anonymized, source-free evaluation rows."""

import argparse
import csv
import io
import json
import math
import re
from collections import Counter

from research.label_recovery.panel import same_or_new
from scripts.studio.field.decision_ledger import Ledger, usd
from scripts.studio.field.decision_screen import NOISE_MIN, USEFUL_MAX

from .confirmation import AUDIT
from .decision_pass import PRIVATE, load
from .filter_draw import LOCAL, PUBLIC
from .queue import file_hash
from .receipts import canonical, digest
from .routing import NOISE, USEFUL, passed, register, verified
from .run import read_lines

HEAD = (
    "id",
    "group",
    "genre",
    "language",
    "signal",
    "reference",
    "useful",
    "uncertain",
    "noise",
    "tokens",
)
KNOWN = ("useful", "uncertain", "noise")
CONFIG = {
    "study": (720, LOCAL, "sample.json", "private"),
    "confirm": (1080, AUDIT, "confirmation.json", "packets"),
}


def load_votes(path, expected):
    with path.open(encoding="utf8", newline="") as f:
        reader = csv.DictReader(f, delimiter="\t")
        if reader.fieldnames != ["id", "value", "reason"]:
            raise ValueError("Unexpected assessment fields")
        rows = list(reader)
    if [r["id"] for r in rows] != expected or len(set(expected)) != len(expected):
        raise ValueError("Unpaired reader labels")
    if any(None in r or r["value"] not in KNOWN or not (r["reason"] or "").strip() for r in rows):
        raise ValueError("Missing assessment")
    return {r["id"]: r["value"] for r in rows}


def export(phase):
    n, root, source, field = CONFIG[phase]
    ledger = Ledger()
    records = list(load(phase))
    decisions = list(read_lines(PRIVATE / f"decision-{phase}.jsonl"))
    manifest = json.loads((PUBLIC / source).read_bytes())
    files = {}
    votes = {}
    for i in range(3):
        p = root / f"packet-{i}.jsonl"
        if file_hash(p) != manifest[field][p.name]:
            raise ValueError("Packet drift")
        packet = list(read_lines(p))
        if packet != [{"id": r["id"], "passage": r["passage"]} for r in records[i::3]]:
            raise ValueError("Different passage or ID")
        path = root / f"a-{i}.tsv"
        files[path.name] = file_hash(path)
        votes.update(load_votes(path, [r["id"] for r in packet]))
    if len(votes) != n or len(records) != n or len(decisions) != n:
        raise ValueError("Wrong study size")
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter="\t", lineterminator="\n")
    writer.writerow(HEAD)
    for r, d in zip(records, decisions, strict=True):
        verified(ledger, r, d)
        v = d["probabilities"] or {}
        writer.writerow(
            (
                r["id"],
                r["group"],
                r["genre"],
                r["language"],
                int(r["signal"]),
                votes[r["id"]],
                *(v.get(k, "") for k in KNOWN),
                d["tokens"],
            )
        )
    body = buf.getvalue().encode()
    seal = {
        "packet_manifest": file_hash(PUBLIC / source),
        "readings": files,
        "rows": digest(body),
        "decisions": file_hash(PRIVATE / f"decision-{phase}.jsonl"),
        "policy": file_hash(PUBLIC / "thresholds.json"),
    }
    same_or_new(PUBLIC / f"{phase}.tsv", body)
    same_or_new(PUBLIC / f"{phase}-seal.json", canonical(seal) + b"\n")


def read_public(phase):
    n, _, manifest, _ = CONFIG[phase]
    seal = json.loads((PUBLIC / f"{phase}-seal.json").read_bytes())
    path = PUBLIC / f"{phase}.tsv"
    if (
        seal["packet_manifest"] != file_hash(PUBLIC / manifest)
        or seal["rows"] != file_hash(path)
        or seal["policy"] != file_hash(PUBLIC / "thresholds.json")
    ):
        raise ValueError("Study seal mismatch")
    with path.open(encoding="utf8") as f:
        reader = csv.DictReader(f, delimiter="\t")
        if reader.fieldnames != list(HEAD):
            raise ValueError("Columns changed")
        rows = list(reader)
    if len(rows) != n or len({r["id"] for r in rows}) != n:
        raise ValueError("Duplicate or missing item")
    for r in rows:
        if (
            not re.fullmatch("[a-f0-9]{16}", r["id"])
            or r["reference"] not in KNOWN
            or r["signal"] not in ("0", "1")
            or r["group"] not in ("selected", "outside")
        ):
            raise ValueError("Invalid case")
        r["tokens"] = int(r["tokens"])
        r["signal"] = bool(int(r["signal"]))
        r["hold"] = all(not r[k] for k in KNOWN)
        if not r["hold"]:
            for k in KNOWN:
                r[k] = float(r[k])
            if not (
                all(0 <= r[k] <= 1 for k in KNOWN) and abs(sum(r[k] for k in KNOWN) - 1) < 1e-5
            ):
                raise ValueError("Invalid probability")
    cells = Counter((r["group"], r["language"], r["genre"]) for r in rows)
    if len(cells) != 24 or any(
        v != n // 36 * (2 if lang == "english" else 1) for (_, lang, _), v in cells.items()
    ):
        raise ValueError("Incorrect diagnostic weights")
    return rows


def upper(k, n):
    """One-sided 95% Clopper-Pearson upper bound conditional on n independent items."""
    if not 0 <= k <= n:
        raise ValueError("Invalid counts")
    if not n:
        return None
    if k == n:
        return 1.0
    if k == 0:
        return 1 - 0.05 ** (1 / n)
    coefficients = [math.log(math.comb(n, i)) for i in range(k + 1)]
    lo, hi = k / n, 1.0
    for _ in range(48):
        p = (lo + hi) / 2
        a, b = math.log(p), math.log1p(-p)
        if sum(math.exp(c + i * a + (n - i) * b) for i, c in enumerate(coefficients)) > 0.05:
            lo = p
        else:
            hi = p
    return hi


def revised(r):
    return not r["hold"] and r["noise"] >= NOISE and r["useful"] <= USEFUL


STRATEGIES = {
    "keep": lambda r: False,
    "ranked_only": lambda r: r["group"] == "outside",
    "signal_only": lambda r: not r["signal"],
    "initial": lambda r: not r["hold"] and r["noise"] >= NOISE_MIN and r["useful"] <= USEFUL_MAX,
    "revised": revised,
}


def results(rows, skip):
    ref = Counter(r["reference"] for r in rows)
    deferred = Counter(r["reference"] for r in rows if skip(r))
    return dict(
        input=len(rows),
        hold=sum(r["hold"] for r in rows),
        useful=ref["useful"],
        uncertain=ref["uncertain"],
        noise=ref["noise"],
        defer=deferred.total(),
        noise_deferred=deferred["noise"],
        uncertain_deferred=deferred["uncertain"],
        misses=deferred["useful"],
        upper95=upper(deferred["useful"], ref["useful"]),
    )


def summarize(rows):
    groups = {"all": rows}
    for name in ("group", "language", "genre"):
        for value in sorted({r[name] for r in rows}):
            groups[value] = [r for r in rows if r[name] == value]
    summaries = {}
    for name, part in groups.items():
        priority = Counter(r["reference"] for r in part if not r["hold"] and r["useful"] >= 0.5)
        tokens = sum(r["tokens"] for r in part)
        summaries[name] = {
            "priority": dict(priority),
            "tokens": tokens,
            "usd": usd(tokens),
            "strategies": {key: results(part, fn) for key, fn in STRATEGIES.items()},
        }
    return summaries


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=CONFIG)
    cli.add_argument("--export", action="store_true")
    args = cli.parse_args()
    phase = args.phase
    register()
    if args.export:
        export(phase)
    result = summarize(read_public(phase))
    block = result["all"]["strategies"]["revised"]
    report = {
        "phase": phase,
        "results": result,
        "can_defer": passed(block) if phase == "confirm" else None,
    }
    same_or_new(PUBLIC / f"{phase}-results.json", canonical(report) + b"\n")
    print(phase, report["can_defer"], result["all"])
    for name in ("selected", "outside", "english", "schinese"):
        print(name, result[name]["strategies"]["revised"])


if __name__ == "__main__":
    main()
