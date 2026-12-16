"""Reconcile the eligible pairs, private checks, editorial decisions and published index."""

import argparse
import json
import os
import re
from collections import Counter
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from funatlas.flash import request_digest
from funatlas.studio.fieldwork import SCREENING, Edition, Observation, expanded_pack
from funatlas.studio.pack import rows
from funatlas.studio.records import ChangeLink
from funatlas.studio.timeline import gap

from .audit import lines, require, tsv
from .chronology import batches, match_request
from .screening import derive

REASONS = {"different-action", "different-condition", "unclear", "broad", "label"}
COLUMNS = {"change", "review", "decision", "reason"}


def verify(pack, keys, ledger: Path, sheet: Path):
    editorial = {}
    for row in tsv(sheet):
        pair = row["change"], row["review"]
        require(row.keys() == COLUMNS and pair not in editorial, "Invalid editorial entry")
        editorial[pair] = row["decision"], row["reason"]
    stats = Counter()
    candidates = []
    for (change, batch), rec in zip(batches(pack, keys), lines(ledger), strict=True):
        require(
            rec.keys() == {"change", "reviews", "proposals", "calls"}
            and rec["change"] == change
            and rec["reviews"] == batch
            and len(rec["calls"]) == len(rec["proposals"]) + 1
            and rec["calls"][0]["input_sha256"]
            == request_digest(match_request(pack, change, batch)),
            "Changed comparison scope or request",
        )
        stats.update(batches=1, eligible=len(batch), proposed=len(rec["proposals"]))
        seen = set()
        for proposal in rec["proposals"]:
            pair = ChangeLink.model_validate(proposal["pair"])
            evidence = proposal["anchors"]
            require(
                proposal.keys() == {"pair", "anchors"}
                and pair.change == change
                and pair.review in batch
                and pair.review not in seen
                and isinstance(evidence, list)
                and len(evidence) in (0, 2)
                and all(re.fullmatch("[0-9a-f]{64}", h) for h in evidence),
                "Changed or duplicate comparison",
            )
            seen.add(pair.review)
            if not evidence:
                continue
            stats["supported"] += 1
            action, reason = editorial.pop((change, pair.review), (None, None))
            if action == "reject" and reason in REASONS:
                stats["editorial_rejections"] += 1
                continue
            require(
                action == "retain" and reason == pair.relation,
                "Missing or conflicting editorial assessment",
            )
            signed = gap(pack, pair.review, change)
            candidates.append((abs(signed), change, pair.review, signed, pair))
    require(not editorial, "Unused editorial assessment")
    chosen = []
    used = set()
    for _, change, review, signed, link in sorted(candidates):
        if {change, review} & used:
            stats["overlap"] += 1
            continue
        chosen.append(link)
        used.update((change, review))
        stats["review_first" if signed < 0 else "announcement_first"] += 1
        stats[link.relation] += 1
    stats.update(linked=len(chosen), titles=len({pack.apps[p.change] for p in chosen}))
    return tuple(chosen), dict(stats)


def publish(root: Path, ledger: Path, sheet: Path, output: Path, *, decisions: Path | None = None):
    pack = expanded_pack(root)
    manifest = Edition.model_validate_json((root / "manifest.json").read_bytes())
    if manifest.timeline or not manifest.views or output.exists():
        raise ValueError("Publish once after the player contrast stage to a fresh directory")
    keys = [r.note.key for r in rows(root / "observations.jsonl", Observation)]
    links, stats = verify(pack, keys, ledger, sheet)
    require(links, "No verified links")
    with TemporaryDirectory(dir=output.parent) as tmp:
        result = Path(tmp)
        names = ["observations.jsonl", "views.jsonl", "comparisons.jsonl"]
        if manifest.catalog_sha256:
            names.extend(["taxonomy.json", "catalog.jsonl"])
        if manifest.rules_sha256:
            names.append("rules.jsonl")
        for name in names:
            (result / name).write_bytes((root / name).read_bytes())
        (result / "chronology.jsonl").write_bytes(ledger.read_bytes())
        content = "".join(pair.model_dump_json() + "\n" for pair in links).encode()
        (result / "timeline.jsonl").write_bytes(content)
        updates = {"timeline_sha256": sha256(content).hexdigest(), "timeline": len(links)}
        if decisions is not None:
            screening = SCREENING.dump_json(derive(decisions)) + b"\n"
            (result / "screening.json").write_bytes(screening)
            updates["screening_sha256"] = sha256(screening).hexdigest()
        final = manifest.model_copy(update=updates)
        (result / "manifest.json").write_text(final.model_dump_json(indent=2) + "\n")
        checked = expanded_pack(result)
        require(checked.timeline == links, "Published links changed")
        result.rename(output)
    return stats | {"revision": checked.revision}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("root", "ledger", "sheet", "decisions", "out"):
        p.add_argument("--" + arg, type=Path, required=True)
    args = p.parse_args()
    os.umask(0o077)
    print(
        json.dumps(
            publish(args.root, args.ledger, args.sheet, args.out, decisions=args.decisions),
            indent=2,
        )
    )
