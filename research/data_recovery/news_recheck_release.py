"""Require both complete pairs and open each receipt against the frozen pre-reading frame."""

import re
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path

from funatlas.studio.fieldwork import Observation
from funatlas.studio.sources import Span
from research.label_recovery.panel import check
from scripts.studio.field.annotation import BAD_OUTPUT, ENGLISH
from scripts.studio.field.decision_ledger import decode
from scripts.studio.field.release import SUBJECT

from . import (
    audit_table,
    format_audit,
    format_trial,
    news_census,
    news_changes,
    news_draw,
    news_edition,
    public_audit,
)
from . import news_recheck_draw as draw
from .claim_report import AUDITS
from .queue import PARENT, file_hash
from .receipts import canonical, digest

FORMAT = "funatlas-news-recheck-1"
FOLDER = news_edition.ROOT / "recheck"
DATA = FOLDER / "observations.jsonl"
MANIFEST = FOLDER / "manifest.json"
RATINGS = AUDITS / "news-recheck-ratings.tsv"
RESULTS = AUDITS / "news-recheck-results.json"
DRAW_SHA = "3e7838e56bacceaeedd1ded5e9d77f18a81bd63a9ac116d18e318223cce42dde"
REQUESTS = ("screen", "request", "original", "final_request")
RECEIPT = {"id", "capture", "proof", "evidence", "first_result", "repair_result", *REQUESTS}


def baseline(state):
    """Pin all previous changes, allowing optional review-only additions on the same archive."""
    pack = state.pack
    check(
        not state.high_water
        and state.original_cutoff == pack.plan.cutoff
        and set(pack.changes) == {k for k, n in pack.notes.items() if n.kind == "change"},
        "Expected a historical confirmation edition",
    )
    for name in ("pilot", "confirmation"):
        source, seal = news_edition.raw_files(name)
        check(
            source.absolute() == source.resolve()
            and seal.absolute() == seal.resolve()
            and file_hash(source) == decode(seal.read_bytes())["data"],
            "Changed original release",
        )
    history = []
    for key, transition in sorted(pack.changes.items()):
        note = pack.notes[key]
        app = pack.apps[key]
        source = pack.sources[note.source]
        check(
            key in pack.anchors.get(app, ()) and source.game == pack.games[app].key,
            "Changed game or anchor",
        )
        history.append(
            [
                app,
                note.model_dump(mode="json"),
                source.model_dump(mode="json"),
                transition.model_dump(mode="json"),
            ]
        )
    catalog = [
        (app, game.title, game.status, game.release, game.sha256)
        for app, game in sorted(pack.catalog.items())
    ]
    return digest(canonical([state.base, state.original_cutoff.isoformat(), catalog, history]))


def audit(raw, hashes):
    """Recompute judgments for each pair separately and preserve every control."""
    check(file_hash(draw.DRAW) == DRAW_SHA, "Unrecognized recovery draw")
    approved = draw.public()
    rows = public_audit.parse_table(raw, news_census.FIELDS)
    panels = draw.groups(approved)
    check(
        rows.keys() == approved.keys()
        and set(hashes) == {f"{p}-{r}" for p in panels for r in ("a", "b")}
        and all(draw.SHA.fullmatch(h) for h in hashes.values())
        and len(set(hashes.values())) == len(hashes),
        "Missing, repeated or unexpected readings",
    )
    prior = {k: public_audit.score_pair(prev) for k, (_, prev, _) in approved.items()}
    second = {k: public_audit.score_pair(row) for k, row in rows.items()}
    check(news_census.table(second) == raw, "Noncanonical masked readings")
    agreement = {}
    for part in draw.COUNTS:
        ids = [k for k, (r, _, _) in approved.items() if r["part"] == part]
        controls = [k for k in ids if not draw.unanimous(prior[k])]
        agreement[part] = dict(
            prior=audit_table.by_group(ids, prior),
            second=audit_table.by_group(ids, second),
            controls=audit_table.by_group(controls, second),
            eligible=sum(draw.unanimous(prior[k]) and draw.unanimous(second[k]) for k in ids),
        )
    result = dict(draw=DRAW_SHA, ratings=digest(raw), readers=hashes, agreement=agreement)
    return result, approved, rows


def selection(approved, rows, statements):
    """A later favorable pair can never reopen a prior negative or split decision."""
    check(approved.keys() == rows.keys(), "Wrong decision population")
    seen = set(statements)
    kept, omitted = [], {}
    for uid in sorted(approved):
        row, previous, _ = approved[uid]
        if not draw.unanimous(public_audit.score_pair(previous)):
            omitted[uid] = "prior-pair"
        elif not draw.unanimous(public_audit.score_pair(rows[uid])):
            omitted[uid] = "second-pair"
        elif row["unclear"] == "1":
            omitted[uid] = "unclear-subject"
        elif row["claim"] in seen:
            omitted[uid] = "repeated-claim"
        else:
            seen.add(row["claim"])
            kept.append(uid)
    return kept, omitted


def model_records(event, receipt, route):
    note = event.note
    card = news_changes.Change(
        statement=note.statement,
        topic=note.topics[0],
        phase=event.transition.phase,
        operator=event.transition.operator,
    )
    common = dict(
        key=note.key,
        screen=receipt["screen"],
        request=receipt["request"],
        route=route,
        proposal=card.model_dump(),
        proof=receipt["proof"],
    )
    first = dict(common, final_request=receipt["original"], outcome="review-schema", grades={})
    repair = dict(
        common,
        original=receipt["original"],
        final_request=receipt["final_request"],
        outcome="supported",
        grades=dict.fromkeys(news_changes.CRITERIA, "yes"),
    )
    return first, repair


def validate(receipt, entry, reading, state):
    """Verify the complete claim, its immutable provider path and the two linked masked judgments."""
    mask, previous, initial = entry
    uid = mask["id"]
    tag = format_trial.STUDIES[mask["part"]][-1]
    check(
        set(receipt) == RECEIPT
        and uid == receipt["id"] == reading["id"] == draw.identifier(mask["prior"])
        and digest(canonical([receipt, previous])) == mask["binding"]
        and previous["id"] == mask["prior"]
        and previous["outcome"] == "supported"
        and initial["id"] == mask["initial"]
        and initial["outcome"] == "review-schema"
        and initial["proposal"] == "1"
        and initial["a_support"] == "-"
        and initial["route"] in {"prioritize", "retain", "defer"}
        and draw.unanimous(public_audit.score_pair(previous))
        and draw.unanimous(public_audit.score_pair(reading))
        and all(draw.SHA.fullmatch(receipt[k]) for k in (*REQUESTS, "capture"))
        and len({receipt[k] for k in REQUESTS}) == len(REQUESTS),
        "Unbound receipt or disputed reading",
    )
    event = Observation.model_validate(receipt["evidence"])
    note, source, change = event.note, event.source, event.transition
    listing = state.pack.catalog[event.app]
    check(
        canonical(event.model_dump(mode="json")) == canonical(receipt["evidence"])
        and listing.status == "released"
        and event.sample == "patch"
        and source.channel == "announcement"
        and source.language == "unknown"
        and re.fullmatch("[1-9][0-9]{0,19}", source.gid)
        and 0 < source.created <= state.original_cutoff.timestamp()
        and state.original_cutoff <= source.fetched < state.original_cutoff + timedelta(days=1)
        and note.experience is None
        and len(note.topics) == 1
        and change is not None
        and change.prior is None
        and mask["prior"] == draw.prior_id(mask["part"], note.key)
        and mask["initial"] == news_draw.identifier(tag, note.key)
        and draw.claim_key(note.statement) == mask["claim"]
        and mask["unclear"] == "0"
        and ENGLISH.fullmatch(note.statement)
        and not BAD_OUTPUT.search(note.statement)
        and not SUBJECT.match(note.statement),
        "Invalid historical source or claim",
    )
    when = datetime.fromtimestamp(source.created, UTC).date()
    before = listing.release and when < datetime.fromtimestamp(listing.release, UTC).date()
    limit = news_changes.WARNING + (" It predates the listed release." if before else "")
    cues = [Span.model_validate(cue) for cue in receipt["proof"]]
    first, repair = model_records(event, receipt, initial["route"])
    check(
        note.limit == limit
        and len(cues) == len({cue.sha256 for cue in cues}) == 2
        and len({(cue.start, cue.end) for cue in cues}) == 2
        and all(cue.end <= note.span.end - note.span.start for cue in cues)
        and digest(canonical(first)) == receipt["first_result"]
        and digest(canonical(repair)) == receipt["repair_result"],
        "Changed provider result, caveat or literal proof",
    )
    return event


def exclusions(omitted):
    """Retain the specific model outcome for every input that never reached the second pair."""
    result = dict(omitted)
    for part in draw.COUNTS:
        table = format_audit.paths("format-news-" + part)[2]
        for key, row in public_audit.parse_table(table.read_bytes(), format_audit.HEADER).items():
            if row["outcome"] != "supported":
                result[draw.identifier(key)] = "model-" + row["outcome"]
    return result


def reading_digest(entry, reading, assessment):
    return digest(canonical([entry[1], reading, assessment]))


def project(state, report, records):
    """Rebuild the exact release and its exclusions from the draw and two pairs of masked votes."""
    result, approved, rows = report
    assessment = digest(canonical(result) + b"\n")
    kept, omitted = selection(
        approved, rows, {draw.claim_key(n.statement) for n in state.pack.notes.values()}
    )
    check(set(kept) <= records.keys() <= approved.keys(), "Missing or unexpected receipt")
    observations, output = [], []
    for uid in kept:
        receipt = records[uid]
        event = validate(receipt, approved[uid], rows[uid], state)
        proof = reading_digest(approved[uid], rows[uid], assessment)
        output.append(dict(receipt, reading=proof))
        observations.append(event)
    raw = draw.rows_bytes(output)
    previous = {state.pack.apps[k] for k in state.pack.changes}
    apps = {o.app for o in observations}
    cohorts = {}
    for part, (inputs, passed, prior) in draw.COUNTS.items():
        agreement = result["agreement"][part]
        selected = [
            o for k, o in zip(kept, observations, strict=True) if approved[k][0]["part"] == part
        ]
        cohorts[part] = dict(
            inputs=inputs,
            approved=passed,
            prior=prior,
            second=agreement["second"]["all_three"]["both_yes"],
            controls=passed - prior,
            controls_passed=agreement["controls"]["all_three"]["both_yes"],
            eligible=agreement["eligible"],
            published=len(selected),
            games=len({o.app for o in selected}),
            before_release=sum("predates" in o.note.limit for o in selected),
        )
    totals = {
        k: sum(c[k] for c in cohorts.values()) for k in next(iter(cohorts.values())) if k != "games"
    }
    withheld = exclusions(omitted)
    check(
        totals["inputs"] == len(withheld) + len(kept)
        and totals["eligible"]
        == len(kept)
        + sum(reason in {"unclear-subject", "repeated-claim"} for reason in omitted.values())
        and len({o.source.sha256 for o in observations}) == len(kept)
        and len({r[k] for r in output for k in REQUESTS}) == len(kept) * len(REQUESTS),
        "Unreconciled recoveries or duplicate requests",
    )
    manifest = dict(
        format=FORMAT,
        workflow=file_hash(Path(__file__)),
        baseline=PARENT,
        confirmation=baseline(state),
        assessment=assessment,
        data=digest(raw),
        cohorts=cohorts,
        **totals,
        games=len(apps),
        first=len(apps - previous),
        games_after=len(previous | apps),
        changes_after=len(state.pack.changes) + len(kept),
        by_route=dict(Counter(approved[k][2]["route"] for k in kept)),
        by_operator=dict(Counter(o.transition.operator for o in observations)),
        by_topic=dict(Counter(o.note.topics[0] for o in observations)),
        excluded=withheld,
        by_reason=dict(Counter(withheld.values())),
    )
    seal = canonical(manifest) + b"\n"
    revision = digest(canonical([FORMAT, state.pack.revision, digest(seal)]))
    child = news_edition.attach(state, observations, revision)
    return manifest, raw, child


def verify(state, *, pin):
    for path in (RATINGS, RESULTS, DATA, MANIFEST):
        check(path.is_file() and path.absolute() == path.resolve(), "Unexpected release path")
    check(
        set(FOLDER.iterdir()) == {MANIFEST, DATA} and (pin is None or file_hash(MANIFEST) == pin),
        "Changed recovery release",
    )
    study = RESULTS.read_bytes()
    report = audit(RATINGS.read_bytes(), decode(study)["readers"])
    check(study == canonical(report[0]) + b"\n", "Changed recovery assessment")
    raw = DATA.read_bytes()
    records = {}
    for line in raw.splitlines():
        receipt = decode(line)
        uid = receipt["id"]
        check(uid not in records and "reading" in receipt, "Unpaired or repeated change")
        receipt.pop("reading")
        records[uid] = receipt
    manifest, expected, child = project(state, report, records)
    check(
        expected == raw and MANIFEST.read_bytes() == canonical(manifest) + b"\n",
        "Recovery publication drift",
    )
    return manifest, child
