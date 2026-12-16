"""Compare the selected review passage to a disjoint first-person window offline."""

import argparse
import re
from collections import Counter, defaultdict
from pathlib import Path

from funatlas.studio.genres import LABELS
from research.label_recovery.panel import check
from scripts.studio.field import pagination_frame, passage_index
from scripts.studio.field.decision_ledger import Ledger
from scripts.studio.field.release import SENSITIVE
from scripts.studio.field.selection import UNSAFE, clean_key

from . import (
    alternate_windows,
    expansion,
    inventory,
    older_queue,
    personal_trial,
    player_action,
    review_census,
    source_validation,
    verified_account,
    work,
)
from .claim_report import AUDITS
from .queue import file_hash
from .receipts import canonical, digest
from .restore import ROOT

PLAN = Path(__file__).with_name("window-plan.md")
RUBRIC = PLAN.parent / "rubrics/window.md"
DRAW = AUDITS / "window-draw.json"
MAP = ROOT / "private/window-pairs.json"
GROUPS = ("cue", "person")
SIDES = ("original", "additional")
SIZE = 120
ACTION = re.compile(
    r"\b(?:chose|changed|did|avoided?|tried|gave|stopped|opted|refused|used|restarted|"
    r"started|decided|learned|switched|bought|picked|kept|began|quit|focused|lost|spent|"
    r"moved|took|stayed|forced|earned|turned|played|ended|left|made|ran|went|swapped)\b"
    r"|改|打|试|换|开|停|用|拿|放弃|选|跳|退|只好|重新|没再|找|学|搜",
    re.I,
)


def rank(purpose, key):
    return digest(f"FunAtlas/windows/v1/{purpose}/{key}".encode())


def population():
    masked = personal_trial.diagnostic()
    source = {}
    for ref in player_action.partition("coverage")["retained"]:
        sha = ref["document"]
        if player_action.rank("mask", sha)[:16] in masked:
            continue
        row = inventory.resolve(ref)
        if player_action.stratum(row["passage"]) == "other":
            check(sha not in source and ref["pool"] in ("fresh", "extension"), "Invalid frame")
            source[sha] = ref, row
    check(len(source) == 10585, "Changed unassigned population")
    return source


def prior():
    mask = older_queue.Mask()
    older_queue._inventory(mask)
    for data, info in (
        (inventory.data_path("older"), older_queue.PUBLIC),
        (alternate_windows.OUTPUT, alternate_windows.PUBLIC),
    ):
        manifest = alternate_windows._json(info)
        check(manifest["through"] == older_queue.TOTAL, "Incomplete screen population")
        for row in older_queue._checked(data, manifest["queue"]):
            alternate_windows._reserve(
                mask, row["source"]["sha256"], row["span"]["sha256"], row["passage"]
            )
    return mask


def option(first, start, text, mask):
    raw = text.encode()
    end = start + len(raw)
    old = first["span"]
    if start < old["end"] and old["start"] < end:
        return None
    tag = player_action.stratum(text)
    if tag == "other" or not 1 <= len(text) <= 545 or SENSITIVE.search(text) or UNSAFE.search(text):
        return None
    span = digest(raw)
    if mask.match(None, bytes.fromhex(span), older_queue._norm(text)):
        return None
    if clean_key(text) == clean_key(first["passage"]):
        return None
    group = "cue" if tag == "linked-cue" and ACTION.search(text) else "person"
    chosen = dict(
        first,
        key=first["source"]["key"] + "-" + span[:10],
        span=dict(start=start, end=end, sha256=span),
        passage=text,
    )
    if "origin_key" in first:
        chosen["origin_key"] = first["origin_key"][:-10] + span[:10]
    return group, chosen


def candidates(source, mask):
    root = pagination_frame.INDEX
    check(
        file_hash(root / "manifest.json") == pagination_frame.SEALS["index_manifest_sha256"],
        "Changed passage index",
    )
    result = defaultdict(list)
    target = {bytes.fromhex(k): k for k in source}
    for genre in LABELS:
        with passage_index._open(root, genre) as db:
            rows = db.execute(
                "SELECT d.sha,d.app,d.language,p.start,p.text FROM passages p "
                "JOIN documents d ON d.rowid=p.doc ORDER BY p.rowid"
            )
            for document, app, language, start, text in rows:
                if document not in target:
                    continue
                sha = target[document]
                ref, row = source[sha]
                if ref["app"] != app:
                    continue
                check(
                    ref["genre"] == genre and language == ref["language"], "Changed source binding"
                )
                entry = option(row, start, text, mask)
                if entry:
                    result[sha].append(entry)
    return result


def choose(options, mask):
    groups = {tag: {} for tag in GROUPS}
    for sha in sorted(options, key=lambda k: rank("document", k)):
        choices = sorted(
            options[sha],
            key=lambda pair: (GROUPS.index(pair[0]), rank("window", pair[1]["span"]["sha256"])),
        )
        for group, row in choices:
            text, span = row["passage"], row["span"]["sha256"]
            check(digest(text.encode()) == span, "Changed passage")
            if not mask.match(None, bytes.fromhex(span), older_queue._norm(text)):
                groups[group][sha] = row
                mask.reserve(text, span)
                break
    return groups


def split(groups, source, size=SIZE):
    panels = {"window-1": [], "window-2": []}
    cases = []
    seen = set()
    for group in GROUPS:
        check(len(groups[group]) >= size > 0 and size % 2 == 0, "Insufficient paired documents")
        selected = sorted(groups[group], key=lambda k: rank("sample", k))[:size]
        for i, sha in enumerate(sorted(selected, key=lambda k: rank("assign", k))):
            check(sha not in seen, "Repeated document")
            seen.add(sha)
            ref, first = source[sha]
            second = groups[group][sha]
            row = dict(
                pair=rank("pair", sha)[:16], group=group, language=ref["language"], app=ref["app"]
            )
            for j, (side, record) in enumerate(zip(SIDES, (first, second), strict=True)):
                uid = rank(side, sha)[:16]
                panel = "window-" + str(1 + (i + j) % 2)
                panels[panel].append(dict(id=uid, passage=record["passage"]))
                row[side] = uid
            cases.append(row)
    for items in panels.values():
        items.sort(key=lambda r: rank("order", r["id"]))
    check(len({r["id"] for items in panels.values() for r in items}) == 4 * size, "Repeated slot")
    return panels, sorted(cases, key=lambda c: c["pair"]), seen


def draw(*, write=False):
    source = population()
    mask = prior()
    groups = choose(candidates(source, mask), mask)
    panels, cases, picked = split(groups, source)
    ledger = Ledger()
    originals, alternatives = [], []
    pairs = []
    for sha in sorted(picked):
        ref, first = source[sha]
        check(
            verified_account.read_screened(ledger, ref).passage == first["passage"],
            "Unbound original screen",
        )
        second = next(rows[sha] for rows in groups.values() if sha in rows)
        originals.append(first)
        alternatives.append(second)
        pairs.append([sha, first["span"], second["span"]])
    source_validation.verify_sources(originals)
    source_validation.verify_sources(alternatives)
    files = {}
    for name, items in panels.items():
        path = ROOT / "audit" / name / "packet.jsonl"
        work.check_file(path)
        raw = b"".join(canonical(r) + b"\n" for r in items)
        review_census.freeze(path, raw, write)
        files[name] = dict(count=len(items), sha256=digest(raw))
    work.check_file(MAP)
    review_census.freeze(MAP, canonical(cases) + b"\n", write)
    proof = dict(
        plan=file_hash(PLAN),
        rubric=file_hash(RUBRIC),
        code=file_hash(Path(__file__)),
        frame=file_hash(expansion.PUBLIC / "coverage.json"),
        earlier=file_hash(older_queue.PUBLIC),
        alternate=file_hash(alternate_windows.PUBLIC),
        archive=pagination_frame.SEALS["index_manifest_sha256"],
        unassigned=len(source),
        eligible={g: len(rows) for g, rows in groups.items()},
        sampled=dict(Counter(r["group"] for r in cases)),
        bindings=digest(canonical(pairs)),
        mapping=file_hash(MAP),
        packets=files,
    )
    review_census.freeze(DRAW, canonical(proof) + b"\n", write)
    return proof


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    print(draw(**vars(parser.parse_args())))
