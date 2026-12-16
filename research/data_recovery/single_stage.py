"""Export a single-screen edition with five independently replayable provider receipts."""

import argparse
import re
from collections import Counter
from itertools import batched
from pathlib import Path

from funatlas.studio.fieldwork import Observation
from funatlas.studio.records import Experience, Note, Screening
from funatlas.studio.sources import Source, Span
from funatlas.studio.updates import MAX_ROWS
from research.label_recovery.panel import check
from scripts.studio.field.selection import clean_key

from . import public_edition, single_audit, single_screen, supplement
from .cards import Card
from .inventory import resolve
from .queue import PARENT, file_hash
from .reading import KIND, Item
from .receipts import digest
from .source_validation import verify_sources

FORMAT = "funatlas-review-stage-2"
FIELDS = (*supplement.FIELDS[:6], *single_screen.STAGES)
STRICT = "all-paired"


def proof(wave, *, complete=False):
    result = dict(
        output=file_hash(Path(__file__)),
        audit=file_hash(single_audit.paths(wave)[3]),
        accounting=file_hash(single_audit.cost(wave)),
        protocol=file_hash(single_screen.PLAN),
    )
    if complete:
        from . import strict_review

        result["complete"] = file_hash(strict_review.paths(wave)[2])
    return result


def public(wave, manifest):
    complete = manifest["admission"] == STRICT
    check(
        wave in single_screen.WAVES
        and manifest["format"] == FORMAT
        and manifest["stage"] == wave
        and manifest["individual"] is complete
        and manifest["proof"] == proof(wave, complete=complete),
        "Unexpected single-screen manifest",
    )
    counts = manifest["counts"]
    if complete:
        from . import strict_review

        audit, eligible, votes = strict_review.public(wave)
        full = audit["groups"]["combined"]["all_three"]
        check(
            eligible.keys() == votes.keys()
            and full["n"] == len(eligible)
            and counts["held"] == full["n"] - full["both_yes"]
            and counts["passed"] + counts["repeated_claim"] == full["both_yes"],
            "Missing or disputed individual approval",
        )
        return eligible, votes
    # Replay the historical sample-only records used by the separate census procedure.
    # A qualified batch never authorizes an ungraded release.
    audit, eligible, votes = single_audit.public(wave)
    check(
        manifest["admission"] == "sample-only"
        and audit["qualified"] is False
        and audit["potential"] == len(eligible)
        and counts["held"] == audit["withheld"]
        and counts["passed"] + counts["repeated_claim"] == audit["paired"] + audit["unsampled"],
        "Admission or original counts changed",
    )
    return eligible, votes


def verify_entry(item, row, decision, fingerprint):
    token = single_audit.seal(
        item.note.key,
        item.app,
        item.source.model_dump(mode="json"),
        item.note.span.model_dump(mode="json"),
        item.source.language,
        row["pool"],
        fingerprint,
        [row[k] for k in single_screen.STAGES],
    )
    check(token == decision["entry"], "Modified evidence or incorrect primary receipts")


def convert(wave, ref, result, paired, source):
    single_screen.validate(ref, result, "priority")
    check("checked" in result and source["key"] == ref["item"], "Unchecked or different proposal")
    card = Card.model_validate(result["checked"])
    item = Item(source["key"], source["passage"])
    item.public_safe()
    card.check(item)
    doc = Source.model_validate(source["source"])
    span = Span.model_validate(source["span"])
    raw = item.passage.encode()
    check(
        card.mode in supplement.CAVEAT
        and card.condition is None
        and card.response is None
        and len(card.topics) == 1
        and digest(raw) == span.sha256
        and doc.sha256 == ref["document"]
        and doc.language == ref["language"]
        and source["app"] == ref["app"]
        and source["genre"] == ref["genre"]
        and source["sample"] == ref["sample"],
        "Unbound claim, mode or source",
    )
    cues = [Span.model_validate(c) for c in result["proof"]]
    check(
        len({c.sha256 for c in cues}) == 2 and all(c.check(raw) for c in cues),
        "Incorrect source anchors",
    )
    note = Note(
        key=item.key,
        source=doc.key,
        digest=doc.sha256,
        span=span,
        kind=KIND[card.mode],
        topics=card.topics,
        statement=card.statement,
        limit=supplement.CAVEAT[card.mode]
        + (" This was an Early Access review." if doc.early_access else ""),
        experience=Experience(mechanic=card.mechanic, stance="unassessed", review="model-checked"),
    )
    obj = Observation(app=source["app"], sample=source["sample"], source=doc, note=note)
    hashes = single_screen.digests(result)
    screening = Screening(
        stage="backfill",
        sample=obj.sample,
        appraisal_disputed=False,
        appraisal_unsupported=True,
        final_request_sha256=hashes[-1],
        assistant_checks=("backfill-review",),
    )
    mask = single_audit.mask(wave, item.key) if paired else "unsampled"
    line = (item.key, ref["pool"], ref["route"], card.mode, wave, mask, *hashes)
    check(all(re.fullmatch("[A-Za-z0-9_-]+", s) for s in line), "Unsafe release column")
    return obj, screening, line


def select(wave, pairs, results, seen):
    audit, eligible, votes = results
    check(eligible.keys() == votes.keys(), "Every approval must have two grades")
    selected = []
    consumed = set()
    repeated = 0
    for ref, record in pairs:
        single_screen.validate(ref, record, "priority")
        if "checked" not in record:
            continue
        uid = single_audit.mask(wave, ref["item"])
        check(uid not in consumed and uid in eligible, "Unreviewed or duplicated approval")
        consumed.add(uid)
        reading = votes[uid]
        if not (len(reading) == 2 and all(tuple(r) == (1, 1, 1, 1, 1) for r in reading)):
            continue
        norm = clean_key(record["checked"]["statement"])
        if norm in seen:
            repeated += 1
            continue
        seen.add(norm)
        selected.append((ref, record, True, resolve(ref)))
    check(
        consumed == eligible.keys()
        and len(selected) + repeated == audit["groups"]["combined"]["all_three"]["both_yes"],
        "Wrong set of admissible claims",
    )
    return selected, repeated


def stage(wave, *, write=False):
    from . import strict_review

    parents = (
        *public_edition.PANELS,
        "reach",
        "remainder",
        *single_screen.WAVES[: single_screen.WAVES.index(wave)],
    )
    state, _, _ = public_edition.load(parents)
    pairs, _ = single_audit.run(wave)
    results = strict_review.public(wave)
    selected, repeated = select(
        wave, pairs, results, {clean_key(n.statement) for n in state.pack.notes.values()}
    )
    check(selected, "No publishable observations in this wave")
    verify_sources([s[-1] for s in selected])
    entries = [convert(wave, *s) for s in selected]
    audit, decisions, votes = results
    for item, screening, line in entries:
        row = dict(zip(FIELDS, line, strict=True))
        key = item.note.key
        uid = single_audit.mask(wave, key)
        public_edition.binding(wave, key, row, votes[uid], individual=True, primary=True)
        check(row["route"] == "prioritize", "Cannot publish controls")
        public_edition.sampled_fields(decisions[uid], row, item, state.pack.genres)
        fingerprint = public_edition.observation(item, screening, row)
        verify_entry(item, row, decisions[uid], fingerprint)
    table = ["\t".join(FIELDS), *["\t".join(line) for _, _, line in entries]]
    files = {"reviews.tsv": ("\n".join(table) + "\n").encode("ascii")}
    child = state
    for i, part in enumerate(batched(entries, MAX_ROWS), 1):
        child, files[f"update-{i:03d}.json"] = supplement.supplement(child, part)
    meta = dict(
        format=FORMAT,
        stage=wave,
        baseline=PARENT,
        parent=state.pack.revision,
        child=child.pack.revision,
        proof=proof(wave, complete=True),
        individual=True,
        admission=STRICT,
        files={k: digest(v) for k, v in files.items()},
        counts=dict(
            passed=len(entries),
            held=len(decisions) - audit["groups"]["combined"]["all_three"]["both_yes"],
            repeated_claim=repeated,
            games=len({r.app for r, _, _ in entries}),
            zero_at_baseline=len({s[0]["app"] for s in selected if s[0]["depth"] == 0}),
        ),
    )
    public(wave, meta)
    supplement.store(supplement.DEST / wave, files, meta, write=write)
    replayed, _, totals = public_edition.replay(state, wave)
    check(
        replayed.pack.revision == child.pack.revision and totals == Counter(s[2] for s in selected),
        "Inconsistent public single-screen edition",
    )
    print(
        wave,
        meta["admission"],
        meta["counts"],
        "paired",
        totals[True],
        "unsampled",
        totals[False],
        child.pack.revision,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("wave", choices=single_screen.WAVES)
    cli.add_argument("--write", action="store_true")
    stage(**vars(cli.parse_args()))
