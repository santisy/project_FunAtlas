"""Publish individual self-reports separately from the evaluated primary procedure."""

import argparse
from collections import Counter
from itertools import batched
from pathlib import Path

from funatlas.studio import snapshot
from funatlas.studio.fieldwork import Observation
from funatlas.studio.records import Experience, Note, Screening
from funatlas.studio.sources import Source, Span
from funatlas.studio.updates import MAX_ROWS
from research.label_recovery.panel import check
from scripts.studio.field.selection import clean_key

from . import (
    index_report,
    interactions,
    inventory,
    link_audit,
    personal_audit,
    personal_trial,
    public_audit,
    response_review,
    supplement,
)
from .cards import Card
from .queue import PARENT, file_hash
from .reading import Item
from .receipts import canonical, digest
from .source_validation import verify_sources

STAGES = tuple(f"personal-{wave}" for wave in personal_trial.WAVES)
HEAD = ("key", "mask", "request", "review")
FORMAT = "funatlas-personal-actions-1"


def fields(source, proposal, topic, review):
    doc = Source.model_validate(source["source"])
    span = Span.model_validate(source["span"])
    card = Card.model_validate(dict(**proposal, mode="played", topics=[topic]))
    item = Item(source["key"], source["passage"])
    item.public_safe()
    card.check(item)
    note = Note(
        key=item.key,
        source=doc.key,
        digest=doc.sha256,
        span=span,
        kind="report",
        topics=card.topics,
        statement=card.statement,
        limit=limit(doc),
        experience=Experience(
            mechanic=card.mechanic,
            condition=card.condition,
            response=card.response,
            stance="unassessed",
            review="model-checked",
        ),
    )
    row = Observation(app=source["app"], sample=source["sample"], source=doc, note=note)
    return snapshot.Entry(observation=row, grade="paired", screening=screen(row.sample, review))


def screen(sample, review):
    return Screening(
        stage="backfill",
        sample=sample,
        appraisal_disputed=False,
        appraisal_unsupported=True,
        final_request_sha256=review,
        assistant_checks=("backfill-review",),
    )


def limit(doc):
    return supplement.CAVEAT["played"] + (
        " This was an Early Access review." if doc.early_access else ""
    )


def convert(uid, ref, result, source):
    raw = source["passage"].encode()
    anchors = [Span.model_validate(a) for a in result["anchors"]]
    check(
        ref["cohort"] == "candidate"
        and ref["route"] == "retain"
        and result["outcome"] == "supported"
        and ref["item"] == result["key"] == source["key"]
        and ref["app"] == source["app"]
        and ref["document"] == source["source"]["sha256"]
        and ref["span"] == source["span"]["sha256"] == digest(raw)
        and ref["language"] == source["source"]["language"]
        and ref["sample"] == source["sample"]
        and ref["genre"] == source["genre"]
        and len(anchors) == 2
        and len({a.sha256 for a in anchors}) == 2
        and all(a.check(raw) for a in anchors)
        and min(a.end for a in anchors) <= max(a.start for a in anchors),
        "Personal action source changed",
    )
    entry = fields(source, result["proposal"], result["topic"], result["review"])
    return entry, dict(
        key=result["key"], mask=uid, request=result["request"], review=result["review"]
    )


def check_entry(wave, entry, line, approvals):
    row = entry.observation
    note, doc = row.note, row.source
    key = note.key
    uid = personal_audit.mask(wave, key)
    exp = note.experience
    check(
        key == line["key"]
        and line["mask"] == uid
        and uid in approvals
        and all(link_audit.sha(line[k]) for k in ("request", "review"))
        and line["request"] != line["review"]
        and entry.grade == "paired"
        and entry.screening == screen(row.sample, line["review"])
        and note.limit == limit(doc)
        and note.kind == "report"
        and doc.channel == "review"
        and exp
        and exp.condition
        and exp.response
        and exp.stance == "unassessed"
        and exp.review == "model-checked"
        and len(note.topics) == 1,
        "Expected a qualified personal gameplay account",
    )
    proposal = dict(
        statement=note.statement,
        condition=exp.condition,
        response=exp.response,
        mechanic=exp.mechanic,
    )
    Card.model_validate(dict(**proposal, mode="played", topics=note.topics))
    binding = personal_audit.binding(
        key,
        row.app,
        doc.sha256,
        note.span.sha256,
        proposal,
        note.topics[0],
        line["request"],
        line["review"],
    )
    pair = dict(cue=exp.condition, result=exp.response, type="behavior")
    link = interactions.parse(note.statement, canonical(pair).decode()).get("link")
    check(link and approvals[uid]["binding"] == binding, "Changed personal action or linkage")
    return dict(
        key=key,
        statement_sha256=digest(note.statement.encode()),
        document=doc.sha256,
        passage=note.span.sha256,
        link=link,
        request=line["request"],
        review=line["review"],
    )


def export(wave, entries, lines, approvals):
    issued = {}
    seen = set()
    statements = set()
    check(len(entries) == len(lines) == len(approvals), "Missing approved action")
    for entry, line in zip(entries, lines, strict=True):
        proof = check_entry(wave, entry, line, approvals)
        note = entry.observation.note
        claim = clean_key(note.statement)
        ids = {proof[k] for k in ("key", "passage", "document", "request", "review")}
        check(
            claim
            and claim not in statements
            and not seen.intersection(ids)
            and note.key not in issued,
            "Repeated personal action",
        )
        seen.update(ids)
        statements.add(claim)
        issued[note.key] = proof
    check(list(issued) == sorted(issued), "Unexpected personal record order")
    return issued


def stage_name(wave):
    personal_trial.paths(wave)
    return "personal-" + wave


def projection(wave, entries, lines, approvals):
    issued = export(wave, entries, lines, approvals)
    header = "\t".join(HEAD)
    rows = ["\t".join(row[k] for k in HEAD) for row in lines]
    files = {
        "reviews.tsv": ("\n".join([header, *rows]) + "\n").encode("ascii"),
        "observations.jsonl": b"".join(snapshot.encode(e) for e in entries),
    }
    meta = dict(
        format=FORMAT,
        baseline=PARENT,
        stage=stage_name(wave),
        workflow=file_hash(Path(__file__)),
        initial=file_hash(personal_trial.paths(wave)[-1]),
        audit=file_hash(response_review.paths(wave)[-1]),
        index=digest(link_audit.encode(issued)),
        published=len(issued),
        games=len({r.observation.app for r in entries}),
        files={k: digest(v) for k, v in files.items()},
    )
    return files, meta, issued


def public(wave):
    """Recheck paired grades and every phrase without access to any private source bodies."""
    folder = supplement.DEST / stage_name(wave)
    _, approvals = response_review.public(wave)
    meta = index_report.read_json(folder / "manifest.json")
    rows = public_audit.table(folder / "reviews.tsv", meta["files"]["reviews.tsv"], HEAD, "key")
    data = folder / "observations.jsonl"
    check(
        data.resolve() == data.absolute()
        and file_hash(data) == meta["files"]["observations.jsonl"],
        "Changed personal release",
    )
    entries = [
        snapshot.Entry.model_validate_json(line, strict=True)
        for line in data.read_bytes().splitlines()
    ]
    files, expected, issued = projection(wave, entries, list(rows.values()), approvals)
    supplement.store(folder, files, expected, write=False)
    return entries, meta, issued


def replay(state, wave):
    entries, _, _ = public(wave)
    history = {clean_key(n.statement) for n in state.pack.notes.values()}
    check(
        not state.high_water
        and all(clean_key(e.observation.note.statement) not in history for e in entries),
        "Previously admitted claim or live parent",
    )
    for batch in batched(entries, MAX_ROWS):
        state, _ = supplement.supplement(state, [(e.observation, e.screening, None) for e in batch])
    return state, {e.observation.note.key for e in entries}


def links(stage, pack):
    check(stage in STAGES, "Unknown personal action study")
    entries, meta, issued = public(stage.removeprefix("personal-"))
    for e in entries:
        row = e.observation
        k = row.note.key
        check(
            pack.notes.get(k) == row.note
            and pack.sources.get(row.source.key) == row.source
            and pack.apps.get(k) == row.app
            and pack.screening.get(k) == e.screening,
            "Action from a different release",
        )
    types = Counter(dict.fromkeys(("behavior", "system", "feeling"), 0))
    types["behavior"] = len(entries)
    return dict(
        stage=stage,
        index=meta["index"],
        counts=dict(published=len(entries)),
        audit=meta["audit"],
        types=dict(types),
    ), issued


def publish(wave, *, write=False, workers=8):
    _, _, table, draw, *_ = personal_trial.paths(wave)
    check(table.is_file() and draw.is_file(), "Freeze blind packets before publication")
    initial = personal_audit.run(wave, workers=workers)
    response_review.run(wave, write=write)
    _, approvals = response_review.public(wave)
    check(approvals.keys() <= initial.keys(), "Cannot promote a failed action")
    selected = {k: initial[k] for k in approvals}
    sources = {uid: inventory.resolve(ref) for uid, (ref, _) in selected.items()}
    verify_sources(list(sources.values()))
    entries = []
    lines = []
    for uid, (ref, record) in sorted(selected.items(), key=lambda t: t[1][0]["item"]):
        entry, line = convert(uid, ref, record, sources[uid])
        entries.append(entry)
        lines.append(line)
    files, meta, _ = projection(wave, entries, lines, approvals)
    supplement.store(supplement.DEST / stage_name(wave), files, meta, write=write)
    restored, verified, _ = public(wave)
    check(restored == entries and verified == meta, "Inconsistent personal release")
    print(wave, meta["published"], meta["games"], meta["index"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("wave", choices=personal_trial.WAVES)
    cli.add_argument("--workers", type=int, choices=range(1, 41), default=8)
    cli.add_argument("--write", action="store_true")
    publish(**vars(cli.parse_args()))
