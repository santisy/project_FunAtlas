"""Recount catalog loop support, including every missing description and disagreement."""

import argparse
import json
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

from pydantic import TypeAdapter

from funatlas.flash import MODEL, Completion
from funatlas.studio.billing import FINGERPRINT
from funatlas.studio.genres import LABELS
from funatlas.studio.sources import Digest, Span

from .audit import lines, require, tsv
from .loop_check import LENGTH
from .loop_sources import CATALOG, PLAN_SHA, inventory, sample

ASSESSMENT = "6b709f2115e0003249e02654df220de3161ae7dfada0b2a6dcc0121867079bd1"
JUDGMENTS = "03e04f18aa72b1731a9ed8e46fb6b97a0860049fd9e11e887960972f2b8c4ebb"
HASH = TypeAdapter(Digest)
FROZEN = {
    "loop_sources.py": "33aae45aae91fa58518fe46129c951f1043127eef48203940497f2deb3abb0a5",
    "loop_check.py": "6ae2a1fe65375caf7cfb2b847c11e16e3d2271386ddd40448204a890dccede9f",
}
FILES = ("loops.jsonl", "loop-receipts.jsonl", "loop-validation.tsv")
UNAVAILABLE = {"changed", "missing", "empty", "oversize"}
FAILURES = {"invalid", "unmatched"}


def counts(labels, decisions, *, baseline=False) -> dict:
    matrix = defaultdict(Counter)
    for label, predicted in zip(labels, decisions, strict=True):
        matrix[label][predicted] += 1
    pairs = [(a, b) for a, b in zip(labels, decisions, strict=True) if a != "unavailable"]
    actual = sum(a == "clear" for a, _ in pairs)
    selected = sum(b == "clear" for _, b in pairs)
    matched = sum(a == b == "clear" for a, b in pairs)
    binary = sum((a == "clear") == (b == "clear") for a, b in pairs)
    result = {
        "selected": len(labels),
        "assessable": len(pairs),
        "assistant_clear": actual,
        "flagged_clear": selected,
        "both_clear": matched,
        "binary_agreement": binary,
        "matrix": dict(matrix),
    }
    if not baseline:
        result["exact"] = sum(a == b for a, b in pairs)
    return result


def score(pack, labels, decisions, apps, *, card_tags=False):
    expected = [labels[k] for k in apps]
    result = {
        "model": counts(expected, [decisions[k] for k in apps]),
        "accept_all": counts(expected, ["clear"] * len(apps), baseline=True),
    }
    if card_tags:
        tagged = ("clear" if pack.catalog[k].cross_tag else "unselected" for k in apps)
        result["additional_card_tag"] = counts(expected, list(tagged), baseline=True)
    return result


def coverage(pack, folder):
    requested = set()
    decisions = {}
    for (app, item), row in zip(
        sorted(pack.catalog.items()), lines(folder / FILES[0]), strict=True
    ):
        require(
            set(row) == {"app", "genre", "source", "decision", "spans", "receipt"}
            and row["app"] == app
            and row["source"] == item.sha256
            and row["genre"] == pack.genres[app],
            "Mismatched listing",
        )
        status = row["decision"]
        spans = [Span.model_validate(s) for s in row["spans"]]
        require(
            status in (LENGTH.keys() | UNAVAILABLE | FAILURES)
            and len(spans) == LENGTH.get(status, 0) == len({s.sha256 for s in spans})
            and all(s.end <= item.nbytes for s in spans)
            and (row["receipt"] is None) == (status in UNAVAILABLE),
            "Invalid description assessment",
        )
        if row["receipt"] is not None:
            requested.add(row["receipt"])
        decisions[app] = status
    verified = set()
    off_peak = 0.0
    for obj in lines(folder / FILES[1]):
        require(
            obj.keys() == (Completion.model_fields.keys() - {"content"}) | {"output_sha256"},
            "Unexpected receipt metadata",
        )
        HASH.validate_python(obj.pop("output_sha256"))
        row = Completion.model_validate({**obj, "content": ""})
        key = row.input_sha256
        require(
            key not in verified
            and row.model == MODEL
            and row.fingerprint == FINGERPRINT
            and row.finish == "stop",
            "Unexpected catalog receipt",
        )
        verified.add(key)
        off_peak += row.usage.cost_cny(peak=False)
    require(requested == verified, "Missing or extraneous catalog receipts")
    return decisions, {"distinct_requests": len(verified), "off_peak_cny": round(off_peak, 6)}


def report(folder: Path):
    require(
        sha256((folder / FILES[2]).read_bytes()).hexdigest() == JUDGMENTS,
        "Changed independent assessment",
    )
    for filename, expected in FROZEN.items():
        require(
            sha256(Path(__file__).with_name(filename).read_bytes()).hexdigest() == expected,
            "Changed catalog protocol",
        )
    pack = inventory()
    decisions, usage = coverage(pack, folder)
    labels = {}
    for app, row in zip(sample(pack), tsv(folder / FILES[2]), strict=True):
        require(
            list(row) == ["app", "decision", "reason"]
            and row["app"] == str(app)
            and row["decision"] in (*LENGTH, "unavailable")
            and (row["decision"] == "unavailable") == (decisions[app] in UNAVAILABLE)
            and len(row["reason"].strip()) >= 12
            and row["reason"][0] not in "=+-@"
            and "\n" not in row["reason"],
            "Invalid or misordered assessment",
        )
        labels[app] = row["decision"]
    groups, results = {}, {}
    for genre in LABELS:
        apps = [k for k, g in pack.genres.items() if g == genre]
        cells = {genre: apps}
        if genre != "deckbuilder":
            for tier, selected in (("depth", True), ("light", False)):
                cells[f"{genre}_{tier}"] = [k for k in apps if (k in pack.sampled) == selected]
        for key, members in cells.items():
            groups[key] = Counter(decisions[k] for k in members)
            reviewed = [k for k in members if k in labels]
            results[key] = score(pack, labels, decisions, reviewed, card_tags=key == "deckbuilder")
    return {
        "protocol": PLAN_SHA,
        "code": FROZEN,
        "private_sample": ASSESSMENT,
        "usage": usage,
        "files": {name: sha256((folder / name).read_bytes()).hexdigest() for name in FILES},
        "coverage": Counter(decisions.values()),
        "groups": groups,
        "validation": results,
        "pooled_diagnostic": score(pack, labels, decisions, list(labels)),
    }


def verify(folder: Path = CATALOG):
    expected = json.loads((folder / "loop-audit.json").read_bytes())
    require(report(folder) == expected, "Changed catalog loop study")
    return expected


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    if args.write:
        result = report(CATALOG)
        with (CATALOG / "loop-audit.json").open("x") as f:
            f.write(json.dumps(result, indent=2, sort_keys=True) + "\n")
    result = verify()
    print(result["coverage"], result["pooled_diagnostic"]["model"])


if __name__ == "__main__":
    main()
