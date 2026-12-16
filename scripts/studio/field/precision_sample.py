"""Seal disjoint samples for calibration and testing before inspecting proposed annotations."""

import argparse
import json
import os
from collections import defaultdict
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

from funatlas.studio.cohorts import CatalogRow
from funatlas.studio.fieldwork import Observation
from funatlas.studio.pack import rows

from .annotation import compact
from .audit import PUBLIC, require, tsv
from .capture import digest
from .questions import GROUPS, channel
from .replay import read

PLAN = "5a451d5ec2b1206a3a80fae37f4401310412b1190ce7367cbbeebbc7bdc24c3b"
MASK = "0f418e0f35856a591f613dbc4b65d4e936299a63d2da10c80c7d981ea0a783f0"
PILOT = "99e92809eb09473912141c2871618f7b667d21cf4bceda20aee0abd682cc2e3f"
PLAN_FILE = PUBLIC.parents[2] / "docs/v04/precision-plan.md"
SALT = "funatlas-precision-1/"


def file_hash(path):
    return sha256(path.read_bytes()).hexdigest()


def exposure(row: Observation) -> dict[str, str]:
    source = row.source
    codes = {
        "key_hashes": digest("funatlas-v04-case/" + row.note.key),
        "source_key_hashes": digest("funatlas-v04-source/" + source.key),
        "source_prefixes": source.sha256[:14],
        "span_prefixes": row.note.span.sha256[:10],
    }
    if d := source.discussion:
        codes.update(
            locator_hashes=digest("funatlas-discussion-audit-v2/" + d.url),
            thread_hashes=digest("funatlas-v04-thread/" + d.site + "/" + d.thread),
        )
    return codes


def quota(trial, genre):
    if trial == "calibration":
        return (
            {"en": 5, "zh": 5, "update": 5, "forum": 5}
            if genre == "deckbuilder"
            else {"en": 8, "zh": 8, "update": 4}
        )
    if trial != "test":
        raise ValueError("Unknown precision trial")
    return (
        {"en": 8, "zh": 8, "update": 6, "forum": 8}
        if genre == "deckbuilder"
        else {"en": 12, "zh": 12, "update": 6}
    )


def draw(pool, genres, excluded, trial):
    cells = defaultdict(list)
    seen = set()
    prefix = SALT + trial + "/"
    for row in pool:
        require(row.note.key not in seen, "Repeated input key")
        seen.add(row.note.key)
        if any(value in excluded[k] for k, value in exposure(row).items()):
            continue
        cells[genres.get(row.app, "deckbuilder"), channel(row)].append(row)
    occupied = set()
    for group in GROUPS:
        for role, target in quota(trial, group).items():
            candidates = sorted(
                cells[group, role], key=lambda x: (digest(prefix + x.note.key), x.note.key)
            )
            titles = set()
            used = 0
            for repeated in (False, True):
                for rank, row in enumerate(candidates, 1):
                    if used >= target:
                        break
                    if (row.app in titles) != repeated:
                        continue
                    codes = exposure(row)
                    if occupied.intersection(codes.values()):
                        continue
                    titles.add(row.app)
                    used += 1
                    occupied.update(codes.values())
                    yield (
                        row,
                        dict(
                            key=row.note.key,
                            app=row.app,
                            genre=group,
                            stratum=role,
                            rank=rank,
                            pool=len(candidates),
                            target=target,
                            repeated=repeated,
                        ),
                    )


def seal(root: Path, trial: str, inputs: list[Path]):
    require(
        file_hash(PLAN_FILE) == PLAN and file_hash(PUBLIC / "chronology-pilot.tsv") == PILOT,
        "Changed sampling plan",
    )
    mask = root / "community/exposure-until-casual.json"
    require(file_hash(mask) == MASK, "Changed author exposure mask")
    excluded = {k: set(v) for k, v in read(mask).items()}
    pilot = {key for row in tsv(PUBLIC / "chronology-pilot.tsv") for key in row.values()}
    folders = [root / "admit-registered", root / "admit-casual"]
    pilot_rows = [
        r for r in rows(folders[0] / "observations.jsonl", Observation) if r.note.key in pilot
    ]
    require(len(pilot_rows) == len(pilot), "Missing pilot record")
    if trial == "test":
        prior = root / "precision-calibration/observations.jsonl"
        require(
            file_hash(prior) == read(PUBLIC / "precision-calibration.json")["sha256"],
            "Changed calibration",
        )
        pilot_rows.extend(rows(prior, Observation))
    else:
        require(folders == inputs, "Use registered deck and depth inputs only")
    for item in pilot_rows:
        for k, v in exposure(item).items():
            excluded[k].add(v)
    catalog = folders[1] / "catalog.jsonl"
    entries = list(rows(catalog, CatalogRow))
    groups = {r.row.app: r.genre for r in entries}
    depth = {r.row.app for r in entries if r.sampled}
    pool = [r for folder in inputs for r in rows(folder / "observations.jsonl", Observation)]
    if trial == "calibration":
        require(
            all(r.app not in groups or r.app in depth for r in pool),
            "Light sample leaked into calibration",
        )
    picked = list(draw(pool, groups, excluded, trial))
    jobs = root / ("precision-" + trial)
    jobs.mkdir(mode=0o700)
    source_view = jobs / "sources.jsonl"
    proposed = jobs / "observations.jsonl"
    with proposed.open("x") as full, source_view.open("x") as blind:
        for item, _ in picked:
            print(item.model_dump_json(exclude_none=True), file=full)
            stub = item.model_dump(mode="json", exclude_none=True)
            stub["note"] = {k: stub["note"][k] for k in ("span", "key")}
            stub.pop("transition", None)
            print(compact(stub), file=blind)
    protocol = PUBLIC / ("precision-" + trial + ".json")
    data = {
        "trial": trial,
        "utc": datetime.now(UTC).isoformat(),
        "plan_sha256": PLAN,
        "pilot_sha256": PILOT,
        "mask_sha256": MASK,
        "inputs": [file_hash(f / "observations.jsonl") for f in inputs],
        "catalog": file_hash(catalog),
        "proposals": len(pool),
        "selected": len(picked),
        "source_view_sha256": file_hash(source_view),
        "sha256": file_hash(proposed),
        "code": {
            p: file_hash(Path(__file__).with_name(p + ".py"))
            for p in ("precision_sample", "precision_study", "scrutiny")
        },
        "items": [row for _, row in picked],
    }
    with protocol.open("x") as output:
        print(json.dumps(data, indent=2), file=output)
    print({k: v for k, v in data.items() if k not in ("items", "code")})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private", type=Path, required=True)
    parser.add_argument("--trial", choices=("calibration", "test"), required=True)
    parser.add_argument("--inputs", nargs="+", type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    seal(args.private, args.trial, args.inputs)
