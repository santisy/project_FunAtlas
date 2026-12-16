"""Build an optional chain of model-checked Steam review additions without selecting it for serving."""

import csv
import io
import re
from collections import Counter
from dataclasses import dataclass
from itertools import batched
from pathlib import Path

from funatlas.studio.fieldwork import Observation
from funatlas.studio.records import Experience, Note, Screening
from funatlas.studio.sources import Source, Span
from funatlas.studio.updates import HISTORY_START, MAX_ROWS, Delta, Window, apply, decode, encode
from research.evidence_loop.editions import parent
from research.label_recovery.panel import same_or_new
from scripts.studio.field.selection import clean_key

from . import entailment
from .cards import Card
from .inventory import resolve
from .queue import PARENT
from .reading import KIND, Item
from .receipts import canonical, digest
from .source_validation import verify_sources

DEST = Path("eval/v05/reviews")
FIELDS = (
    "key",
    "pool",
    "route",
    "mode",
    "panel",
    "mask",
    "screen",
    "draft",
    "first_check",
    "classification",
    "second_check",
    "limits_check",
)
CAVEAT = {
    "played": "One player's account of a particular play session. Other players or versions may differ.",
    "opinion": "One player's assessment of a feature. It cannot establish how other players felt or why.",
    "wish": "One player's requested change. The request does not establish that the feature exists or would help.",
    "rule": "One player's description of play. It may depend on the version or situation and needs confirmation.",
}


@dataclass(frozen=True)
class Candidate:
    ref: object
    result: dict
    scope: dict
    panel: str
    mask: str
    votes: tuple | None


def reviewed(candidate, *, individual):
    record = candidate.result
    if (
        candidate.ref["item"] != record["key"]
        or candidate.ref["request"] != record["screen"]
        or candidate.scope["key"] != record["key"]
        or record.get("outcome") != "supported"
        or "checked" not in record
        or "hold" in record
        or "hold" in candidate.scope
        or candidate.scope.get("verdict") != "ok"
        or candidate.scope.get("checks") != {k: "yes" for k in entailment.CRITERIA}
        or record["checked"] != record["proposal"]
        or record["reread"]["decision"] != "ok"
    ):
        return False
    if candidate.votes is None:
        return (
            not individual
            and candidate.mask == "unsampled"
            and candidate.ref["route"] == "prioritize"
        )
    return (
        bool(re.fullmatch(r"[0-9a-f]{16}", candidate.mask))
        and len(candidate.votes) == 2
        and all(tuple(v[:3]) == (1, 1, 1) for v in candidate.votes)
    )


def convert(candidate, source):
    r = candidate.result
    card = Card.model_validate(r["checked"])
    item = Item(source["key"], source["passage"])
    item.public_safe()
    card.check(item)
    s = Source.model_validate(source["source"])
    span = Span.model_validate(source["span"])
    if (
        item.key != r["key"]
        or sha(item.passage) != span.sha256
        or card.condition
        or card.response
        or len(card.topics) != 1
        or card.mode not in CAVEAT
        or not r["independent"]["scores"]
    ):
        raise ValueError("Unsupported proposal")
    raw = item.passage.encode()
    anchors = r["proof"]
    if (
        len(anchors) != 2
        or anchors[0]["sha256"] == anchors[1]["sha256"]
        or any(
            not (0 <= a["start"] < a["end"] <= len(raw))
            or digest(raw[a["start"] : a["end"]]) != a["sha256"]
            for a in anchors
        )
    ):
        raise ValueError("Incorrect source evidence")
    limitation = CAVEAT[card.mode] + (" This was an Early Access review." if s.early_access else "")
    note = Note(
        key=item.key,
        source=s.key,
        digest=s.sha256,
        span=span,
        kind=KIND[card.mode],
        topics=card.topics,
        statement=card.statement,
        limit=limitation,
        experience=Experience(mechanic=card.mechanic, stance="unassessed", review="model-checked"),
    )
    row = Observation(app=source["app"], sample=source["sample"], source=s, note=note)
    hashes = (
        r["screen"],
        r["request"],
        r["final_request"],
        r["independent"]["request"],
        r["reread"]["request"],
        candidate.scope["request"],
    )
    if len(set(hashes)) != 6 or not all(re.fullmatch("[a-f0-9]{64}", s) for s in hashes):
        raise ValueError("Unverified review requests")
    check = Screening(
        stage="backfill",
        sample=row.sample,
        appraisal_disputed=False,
        appraisal_unsupported=True,
        final_request_sha256=hashes[-1],
        assistant_checks=("backfill-review",),
    )
    line = (
        item.key,
        candidate.ref["pool"],
        candidate.ref["route"],
        card.mode,
        candidate.panel,
        candidate.mask,
        *hashes,
    )
    if any(not re.fullmatch("[A-Za-z0-9_-]+", value) for value in line):
        raise ValueError("Unsafe review metadata")
    return row, check, line


def sha(text):
    return digest(text.encode())


def supplement(state, entries):
    if not entries or len(entries) > MAX_ROWS:
        raise ValueError("Invalid supplemental batch size")
    rows = [x[0] for x in entries]
    checks = {row.note.key: check for row, check, _ in entries}
    delta = Delta(
        format="funatlas-review-backfill-1",
        base=state.base,
        parent=state.pack.revision,
        observations=rows,
        screening=checks,
        windows=[
            Window(app=app, channel="review", after=HISTORY_START, through=state.original_cutoff)
            for app in sorted({x.app for x in rows})
        ],
    )
    child = apply(state, delta)
    if (
        child.pack.notes.keys() - state.pack.notes.keys() != checks.keys()
        or child.high_water != state.high_water
    ):
        raise ValueError("Unexpected change outside supplemental notes")
    return child, encode(delta)


def build(state, candidates, *, individual):
    """The caller replays provider receipts, reader votes and the applicable protocol first."""
    passing = []
    stats = Counter()
    seen = {clean_key(n.statement) for n in state.pack.notes.values()}
    for c in candidates:
        if not reviewed(c, individual=individual):
            stats["held"] += 1
            continue
        normalized = clean_key(c.result["checked"]["statement"])
        if normalized in seen:
            stats["repeated_claim"] += 1
            continue
        passing.append((c, resolve(c.ref)))
        stats["passed"] += 1
        seen.add(normalized)
    if not passing:
        raise ValueError("No supported observations in this supplement")
    verify_sources([row for _, row in passing])
    entries = [convert(c, row) for c, row in passing]
    outputs = {}
    initial = state.pack.revision
    for index, batch in enumerate(batched(entries, MAX_ROWS), 1):
        state, data = supplement(state, batch)
        outputs[f"update-{index:03d}.json"] = data
    table = io.StringIO()
    writer = csv.writer(table, delimiter="\t", lineterminator="\n")
    writer.writerow(FIELDS)
    writer.writerows(line for _, _, line in entries)
    outputs["reviews.tsv"] = table.getvalue().encode()
    stats.update(
        {
            "games": len({r.app for r, _, _ in entries}),
            "zero_at_baseline": len(
                {
                    r.app
                    for (c, _), (r, _, _) in zip(passing, entries, strict=True)
                    if c.ref["depth"] == 0
                }
            ),
        }
    )
    manifest = dict(
        format="funatlas-review-stage-1",
        baseline=PARENT,
        parent=initial,
        child=state.pack.revision,
        counts=dict(stats),
        files={k: digest(v) for k, v in outputs.items()},
    )
    return state, outputs, manifest


def store(path, files, manifest, *, write=False):
    if path.is_symlink() or path.resolve() != path.absolute():
        raise ValueError("Invalid stage path")
    if write:
        path.mkdir(parents=True, exist_ok=True)
    for name, data in {**files, "manifest.json": canonical(manifest) + b"\n"}.items():
        dest = path / name
        if dest.parent != path or dest.is_symlink():
            raise ValueError("Invalid stage output")
        if write:
            same_or_new(dest, data)
        elif dest.read_bytes() != data:
            raise ValueError("Published data changed")
    if {x.name for x in path.iterdir()} != set(files) | {"manifest.json"}:
        raise ValueError("Unexpected stage files")


def load(paths):
    state = parent()
    if state.pack.revision != PARENT:
        raise ValueError("Changed original edition")
    for path in paths:
        data = path.read_bytes()
        state = apply(state, decode(data))
        if state.pack.revision != digest(data):
            raise ValueError("Wrong child revision")
    return state
