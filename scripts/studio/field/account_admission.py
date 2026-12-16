"""Two independent source readings and one immutable, inactive historical supplement."""

import csv
import io
import re
from hashlib import sha256
from pathlib import Path

from funatlas.studio.fieldwork import Observation
from funatlas.studio.records import Screening
from funatlas.studio.updates import HISTORY_START, Delta, State, Window, apply


def verdicts(raw: bytes, labels: set[str]) -> dict[str, tuple[int, int, int]]:
    reader = csv.DictReader(io.StringIO(raw.decode()), delimiter="\t")
    if reader.fieldnames != ["id", "support", "useful", "fields", "reason"]:
        raise ValueError("Review fields changed")
    result = {}
    for row in reader:
        key = row["id"]
        if key not in labels or key in result or None in row or not (row["reason"] or "").strip():
            raise ValueError("Unidentified or repeated review")
        a, b, c = row["support"], row["useful"], row["fields"]
        if {a, b, c} - {"1", "0"}:
            raise ValueError("Expected binary marks")
        result[key] = (int(a), int(b), int(c))
    if result.keys() != labels:
        raise ValueError("Incomplete reading")
    return result


def read_seal(base: Path, seal: dict, mapping: dict[str, str]):
    names = ["panel.jsonl", "mapping.json", "records.json", "a.tsv", "b.tsv"]
    inputs = {name: (base / name).read_bytes() for name in names}
    if {name: sha256(raw).hexdigest() for name, raw in inputs.items()} != seal:
        raise ValueError("Review packet changed")
    if inputs["a.tsv"] == inputs["b.tsv"]:
        raise ValueError("Duplicate readings")
    if not mapping or len(set(mapping.values())) != len(mapping):
        raise ValueError("Expected unique masked labels")
    return tuple(verdicts(inputs[name], set(mapping)) for name in ("a.tsv", "b.tsv"))


def supplement(state: State, records: list, mapping: dict, first: dict, second: dict):
    """Produce a preview only. Appraisal is withheld even on agreement about the text."""
    proposals = {r["key"]: r for r in records if r["row"]}
    if (
        len(proposals) != sum(bool(r["row"]) for r in records)
        or set(proposals) != set(mapping.values())
        or len(proposals) != len(mapping)
        or mapping.keys() != first.keys()
        or mapping.keys() != second.keys()
    ):
        raise ValueError("Unexpected proposals or decisions")
    checks = {}
    accepted = []
    for label, key in sorted(mapping.items()):
        if first[label] != (1, 1, 1) or second[label] != (1, 1, 1):
            continue
        proposal = proposals[key]
        row = Observation.model_validate(proposal["row"])
        if (
            key != row.note.key
            or proposal["state"] != "proposed"
            or not row.note.experience
            or row.note.experience.stance != "unassessed"
            or not re.fullmatch(r"[a-f0-9]{64}", proposal["check"])
        ):
            raise ValueError("Invalid screened observation")
        accepted.append(row)
        checks[key] = Screening(
            stage="backfill",
            sample=row.sample,
            appraisal_disputed=False,
            appraisal_unsupported=True,
            final_request_sha256=proposal["check"],
            assistant_checks=("backfill-review",),
        )
    if not accepted:
        return None
    delta = Delta(
        format="funatlas-review-backfill-1",
        base=state.base,
        parent=state.pack.revision,
        observations=accepted,
        screening=checks,
        windows=[
            Window(app=a, channel="review", after=HISTORY_START, through=state.original_cutoff)
            for a in sorted({x.app for x in accepted})
        ],
    )
    preview = apply(state, delta)
    if (
        preview.high_water != state.high_water
        or preview.pack.apps.keys() - state.pack.apps.keys() != checks.keys()
    ):
        raise ValueError("Unexpected edition change")
    return delta
