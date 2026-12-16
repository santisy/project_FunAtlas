"""Replay selected historical Steam supplements and verify the public evidence for every new note."""

import argparse
import re
from collections import Counter
from pathlib import Path

from funatlas.studio.updates import apply, decode
from research.label_recovery.panel import check
from scripts.studio.field.annotation import BAD_OUTPUT, ENGLISH
from scripts.studio.field.decision_ledger import decode as json_object
from scripts.studio.field.release import SENSITIVE
from scripts.studio.field.selection import UNSAFE, clean_key

from . import breadth, breadth_report, public_audit, single_screen, stage_breadth, supplement
from .cards import Card
from .queue import PARENT, file_hash
from .reading import KIND
from .receipts import canonical, digest

PANELS = tuple("breadth-" + p for p in breadth.PANEL)
INDIVIDUAL = ("alternate", *("census-" + w for w in ("remainder", *single_screen.WAVES)))


def panel_name(stage):
    """Individual supplements keep the original panel identity and every original vote."""
    return stage.removeprefix("census-") if stage in INDIVIDUAL else stage


def stage_proof(name, manifest):
    """Require direct agreement on the initial panels and enforce the frozen audit for each later wave."""
    if name in INDIVIDUAL:
        from . import direct_stage

        return direct_stage.public(name, manifest)
    if name in PANELS:
        check(manifest["individual"] is True, "The first panels require individual review")
        decisions, pairs, _, _ = breadth_report.panel(name.removeprefix("breadth-"))
        check(
            manifest["proof"]["workflow"] == file_hash(Path(stage_breadth.__file__)),
            "Changed stage workflow",
        )
        return decisions, pairs
    if name in single_screen.WAVES:
        from . import single_stage

        return single_stage.public(name, manifest)
    from . import bulk

    return bulk.public(name, manifest)


def files(folder, state):
    path = folder / "manifest.json"
    raw = path.read_bytes()
    meta = json_object(raw)
    hashes = meta["files"]
    primary = folder.name in single_screen.WAVES
    if folder.name in INDIVIDUAL:
        from . import direct_stage

        marker, module = direct_stage.FORMAT, direct_stage
    elif primary:
        from . import single_stage

        marker, module = single_stage.FORMAT, single_stage
    else:
        marker, module = "funatlas-review-stage-1", supplement
    check(
        not path.is_symlink()
        and folder.resolve() == folder.absolute()
        and raw == canonical(meta) + b"\n"
        and meta["format"] == marker
        and meta["stage"] == folder.name
        and meta["baseline"] == PARENT
        and state.pack.revision == meta["parent"]
        and meta["proof"]["output"] == file_hash(Path(module.__file__)),
        "Invalid or displaced review stage",
    )
    expected = {"reviews.tsv"}
    if folder.name in INDIVIDUAL:
        check(meta["individual"] is True, "Missing individual checks")
    elif primary:
        check(meta["individual"] is (meta["admission"] == module.STRICT), "Incorrect stage type")
    elif meta["individual"]:
        expected.add("assessments.tsv")
    else:
        expected.add("eligible.tsv")
    versions = sorted(set(hashes) - expected)
    check(
        bool(versions)
        and versions == [f"update-{i:03d}.json" for i in range(1, len(versions) + 1)]
        and expected <= hashes.keys()
        and hashes[versions[-1]] == meta["child"]
        and {p.name for p in folder.iterdir()} == set(hashes) | {"manifest.json"},
        "Missing or extra stage files",
    )
    for name, sha in hashes.items():
        source = folder / name
        check(
            source.is_file() and not source.is_symlink() and file_hash(source) == sha,
            "Stage hash mismatch",
        )
    return meta, versions


def binding(tag, key, row, pair, *, individual, primary=False):
    """Do not let a known negative vote turn into an apparently unsampled release."""
    mask = digest(f"FunAtlas/audit/{tag}/blind/{key}".encode())[:16]
    if pair is None:
        check(
            not individual and row["route"] == "prioritize" and row["mask"] == "unsampled",
            "Missing review",
        )
    else:
        check(
            row["mask"] == mask and len(pair) == 2 and all(v[4] == 1 for v in pair),
            "Masked reader disagreement",
        )
    columns = single_screen.STAGES if primary else supplement.FIELDS[6:]
    check(
        not primary or (tag in (*single_screen.WAVES, "alternate") and "classification" not in row),
        "Unexpected receipt type",
    )
    requests = [row[k] for k in columns]
    check(
        row["panel"] == tag
        and (
            row["pool"] == "alternate"
            if tag == "alternate"
            else row["pool"] in {"fresh", "extension", "recover", "older"}
        )
        and row["route"] in {"prioritize", "audit", "retain"}
        and len(set(requests)) == len(columns)
        and all(re.fullmatch("[0-9a-f]{64}", x) for x in requests),
        "Invalid or duplicated review receipts",
    )


def observation(record, screening, row):
    note, source = record.note, record.source
    x = note.experience
    mode = row["mode"]
    check(
        mode in supplement.CAVEAT
        and KIND[mode] == note.kind
        and x is not None
        and x.review == "model-checked"
        and x.stance == "unassessed"
        and not x.condition
        and not x.response
        and len(note.topics) == 1
        and note.limit
        == supplement.CAVEAT[mode]
        + (" This was an Early Access review." if source.early_access else "")
        and screening.final_request_sha256 == row["limits_check"]
        and screening.appraisal_unsupported
        and not screening.appraisal_disputed,
        "Incorrect attribution or check for a new observation",
    )
    for text in (note.statement, x.mechanic):
        check(
            ENGLISH.fullmatch(text)
            and not any(rx.search(text) for rx in (BAD_OUTPUT, UNSAFE, SENSITIVE)),
            "Sensitive or unsafe public text",
        )
    card = Card(statement=note.statement, mode=mode, topics=note.topics, mechanic=x.mechanic)
    return digest(canonical(card.model_dump()))


def sampled_fields(grade, row, item, genres):
    """Reunite each sampled vote with its original classification and source stratum."""
    check(
        grade["group"] == "passed"
        and grade["origin"] == row["pool"]
        and grade["mode"] == row["mode"]
        and item.note.topics == [grade["topic"]]
        and grade["language"] == item.source.language
        and grade["genre"] == genres[item.app],
        "Sampled field or eligibility changed",
    )


def replay(state, name, *, claims=None):
    check(bool(re.fullmatch("[a-z0-9-]+", name)), "Invalid stage name")
    folder = supplement.DEST / name
    meta, versions = files(folder, state)
    decisions, votes = stage_proof(name, meta)
    panel = panel_name(name)
    primary = panel in (*single_screen.WAVES, "alternate")
    if primary:
        from . import single_stage

        fields = single_stage.FIELDS
    else:
        fields = supplement.FIELDS
    rows = public_audit.table(folder / "reviews.tsv", meta["files"]["reviews.tsv"], fields, "key")
    sequence = iter(rows)
    games = set()
    prior = (
        {clean_key(n.statement) for n in state.pack.notes.values()} if claims is None else claims
    )
    paths = []
    seen = Counter()
    for version in versions:
        path = folder / version
        paths.append(path)
        data = path.read_bytes()
        check(digest(data) == meta["files"][version], "Delta changed")
        delta = decode(data)
        check(delta.historical, "Expected historical reviews")
        for item in delta.observations:
            note = item.note
            key = note.key
            mask = digest(f"FunAtlas/audit/{panel}/blind/{key}".encode())[:16]
            check(
                next(sequence, None) == key and clean_key(note.statement) not in prior,
                "Unexpected or repeated observation",
            )
            prior.add(clean_key(note.statement))
            row = rows[key]
            direct = meta["individual"] or meta.get("admission") == "sample-only"
            binding(panel, key, row, votes.get(mask), individual=direct, primary=primary)
            if name in PANELS:
                decision = decisions.get(mask)
                check(
                    decision
                    and decision["scope"] == "ok"
                    and all(decision[k] == row[k] for k in ("pool", "route", "mode")),
                    "Ineligible scope disposition",
                )
            check(mask in decisions, "No eligible entry for this note")
            sampled_fields(decisions[mask], row, item, state.pack.genres)
            fingerprint = observation(item, delta.screening[key], row)
            if name not in PANELS:
                check(
                    row["route"] == "prioritize" and decisions[mask]["card"] == fingerprint,
                    "Control or changed claim in release cohort",
                )
            if primary:
                single_stage.verify_entry(item, row, decisions[mask], fingerprint)
            elif name in INDIVIDUAL:
                from . import review_census

                review_census.verify_entry(panel, item, row, decisions[mask], fingerprint)
            games.add(item.app)
            seen[row["mask"] != "unsampled"] += 1
        state = apply(state, delta)
    check(
        next(sequence, None) is None
        and len(rows) == meta["counts"]["passed"]
        and len(games) == meta["counts"]["games"]
        and state.pack.revision == meta["child"]
        and not state.high_water,
        "Stage totals or revision differ",
    )
    return state, paths, seen


def load(stages):
    check(
        stages
        and len(stages) == len(set(stages))
        and tuple(stages[: len(PANELS)]) == PANELS[: len(stages)],
        "The coverage panels must be replayed in order",
    )
    state = supplement.load([])
    prior = {clean_key(n.statement) for n in state.pack.notes.values()}
    deltas = []
    totals = Counter()
    for name in stages:
        state, paths, counts = replay(state, name, claims=prior)
        deltas.extend(paths)
        totals.update(counts)
    return state, deltas, totals


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stages", nargs="*")
    state, paths, counts = load(cli.parse_args().stages or PANELS)
    print(
        "Edition",
        state.pack.revision,
        "notes",
        len(state.pack.notes),
        "added",
        counts.total(),
        "individually reviewed",
        counts[True],
        "not sampled",
        counts[False],
    )
