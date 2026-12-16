"""An opt-in historical announcement supplement. Never advance the live update cursors."""

import argparse
import re
from collections import Counter
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

from funatlas.studio.fieldwork import Observation
from funatlas.studio.sources import Game, Plan, Span
from funatlas.studio.updates import HISTORY_START, Window, _check_row
from research.evidence_loop.editions import parent
from research.label_recovery.panel import check, same_or_new
from scripts.studio.field.annotation import BAD_OUTPUT, ENGLISH
from scripts.studio.field.decision_ledger import decode
from scripts.studio.field.release import SUBJECT
from scripts.studio.field.selection import clean_key

from . import news_assessment, news_census, news_changes, news_draw, news_screen
from .queue import PARENT, file_hash
from .receipts import canonical, digest

ROOT = Path("eval/v05/changes")
FORMAT = "funatlas-archived-changes-1"


def receipt(part, row, record, issued):
    uid = news_draw.identifier(part, row.note.key)
    return dict(
        id=uid,
        reading=issued[uid],
        evidence=row.model_dump(mode="json"),
        proof=record["proof"],
        screen=record["screen"],
        request=record["request"],
        final_request=record["final_request"],
    )


def validate(part, record, issued, outcomes, pack):
    check(
        set(record) == {"id", "reading", "evidence", "proof", "screen", "request", "final_request"},
        "Unexpected historical change fields",
    )
    event = Observation.model_validate(record["evidence"])
    uid, note, source, change = record["id"], event.note, event.source, event.transition
    listing = pack.catalog[event.app]
    check(
        event.model_dump(mode="json") == record["evidence"]
        and listing.status == "released"
        and event.sample == "patch"
        and source.channel == "announcement"
        and int(source.gid) > 0
        and change is not None
        and change.prior is None
        and note.experience is None
        and len(note.topics) == 1
        and uid == news_draw.identifier(part, note.key)
        and uid in issued
        and issued[uid] == record["reading"]
        and ENGLISH.fullmatch(note.statement)
        and not BAD_OUTPUT.search(note.statement)
        and not SUBJECT.match(note.statement),
        "Change is ineligible, ambiguous or disagrees with its audit",
    )
    when = datetime.fromtimestamp(source.created, UTC).date()
    before = listing.release and when < datetime.fromtimestamp(listing.release, UTC).date()
    caveat = news_changes.WARNING + (" It predates the listed release." if before else "")
    check(note.limit == caveat, "Missing version boundary")
    card = news_changes.Change(
        statement=note.statement, topic=note.topics[0], phase=change.phase, operator=change.operator
    )
    cues = [Span.model_validate(c) for c in record["proof"]]
    check(
        len(cues) == len({x.sha256 for x in cues}) == 2
        and all(c.end <= note.span.end - note.span.start for c in cues)
        and all(
            re.fullmatch("[0-9a-f]{64}", record[k]) for k in ("screen", "request", "final_request")
        ),
        "Unbound historical evidence",
    )
    ref = outcomes[uid]
    token = news_assessment.binding(
        part,
        dict(record, key=note.key, route=ref["route"], proposal=card.model_dump()),
        record["evidence"],
    )
    check(ref["outcome"] == "supported" and ref["binding"] == token, "Changed historical claim")
    return event


def attach(state, observations, revision):
    """Apply additions to a copy at the old cutoff without issuing a forward delta."""
    pack = state.pack
    check(
        not state.high_water and state.original_cutoff == pack.plan.cutoff,
        "Historical supplement requires a pinned snapshot",
    )
    games, sources, notes = pack.games.copy(), pack.sources.copy(), pack.notes.copy()
    apps, changes = pack.apps.copy(), pack.changes.copy()
    anchors = {app: list(keys) for app, keys in pack.anchors.items()}
    docs = {s.sha256 for s in sources.values()} | {g.sha256 for g in pack.catalog.values()}
    spans = {n.span.sha256 for n in notes.values()} | {
        p.span.sha256 for p in pack.proposals.values()
    }
    announcements = {int(s.gid) for s in sources.values() if s.gid}
    statements = {clean_key(n.statement) for n in notes.values()}
    for event in observations:
        note, source, app = event.note, event.source, event.app
        gid = int(source.gid)
        key = clean_key(note.statement)
        check(
            note.key not in apps
            and note.key not in pack.studies
            and note.key not in notes
            and source.key not in sources
            and source.sha256 not in docs
            and note.span.sha256 not in spans
            and gid not in announcements
            and key not in statements,
            "Repeated source, announcement or claim",
        )
        if app not in games:
            title = pack.catalog[app].title
            games[app] = Game(
                key=f"g{app}",
                app_id=app,
                name=title,
                alias=title[:50],
                news_before=state.original_cutoff.date(),
            )
        window = Window(
            app=app, channel="announcement", after=HISTORY_START, through=state.original_cutoff
        )
        _check_row(event, games[app], window, pack)
        docs.add(source.sha256)
        spans.add(note.span.sha256)
        announcements.add(gid)
        statements.add(key)
        sources[source.key] = source
        changes[note.key] = event.transition
        notes[note.key] = note
        apps[note.key] = app
        anchors.setdefault(app, []).append(note.key)
    plan = Plan.model_validate(dict(pack.plan.model_dump(), games=list(games.values())))
    return replace(
        state,
        pack=replace(
            pack,
            revision=revision,
            plan=plan,
            games=games,
            sources=sources,
            notes=notes,
            changes=changes,
            apps=apps,
            anchors=anchors,
        ),
    )


def forward(part, state, data, exclusions, report):
    """Verify the complete release, including any skipped statements and their reasons."""
    _, outcomes, issued = report
    observations = []
    counted = set()
    for line in data.splitlines():
        record = decode(line)
        check(
            line == canonical(record) and record["id"] not in counted,
            "Duplicate or malformed change",
        )
        counted.add(record["id"])
        observations.append(validate(part, record, issued, outcomes, state.pack))
    check(
        data.endswith(b"\n")
        and not counted.intersection(exclusions)
        and counted | set(exclusions) == issued.keys()
        and set(exclusions.values()) <= {"unclear-subject", "repeated-claim"},
        "Incorrect final selection",
    )
    old = {state.pack.apps[k] for k in state.pack.changes}
    apps = {o.app for o in observations}
    return dict(
        format=FORMAT,
        part=part,
        baseline=PARENT,
        code=file_hash(Path(__file__)),
        audit=file_hash(news_assessment.paths(part)[2]),
        extra=file_hash(news_census.SUMMARY) if part == "confirmation" else None,
        data=digest(data),
        additions=len(observations),
        games=len(apps),
        first=len(apps - old),
        excluded=exclusions,
        before_release=sum("predates" in o.note.limit for o in observations),
        readings=dict(Counter(issued[k] for k in counted)),
        by_route=dict(Counter(outcomes[k]["route"] for k in counted)),
        by_operator=dict(Counter(o.transition.operator for o in observations)),
        by_topic=dict(Counter(o.note.topics[0] for o in observations)),
    ), observations


def raw_files(part):
    check(part in news_screen.COHORTS, "Unknown historical changes")
    folder = ROOT / part
    return folder / "observations.jsonl", folder / "manifest.json"


def replay(state, part):
    source, seal = raw_files(part)
    check(
        all(
            p.is_file() and not p.is_symlink() and p.absolute() == p.resolve()
            for p in (source, seal)
        )
        and {p.name for p in source.parent.iterdir()} == {source.name, seal.name},
        "Unexpected announcement artifacts",
    )
    raw = seal.read_bytes()
    manifest, observations = forward(
        part, state, source.read_bytes(), decode(raw)["excluded"], news_census.audit(part)
    )
    check(raw == canonical(manifest) + b"\n", "Historical supplement drift")
    child = digest(canonical([FORMAT, state.pack.revision, digest(raw)]))
    return attach(state, observations, child)


def load(state, through):
    check(through in news_screen.COHORTS, "Unknown cohort")
    for name in news_screen.COHORTS:
        state = replay(state, name)
        if name == through:
            break
    return state


def stage(part, *, write=False):
    rows, fragments, results, report = news_census.collect(part, write=write)
    issued = report[-1]
    state = parent()
    check(state.pack.revision == PARENT, "Parent drift")
    if part == "confirmation":
        state = replay(state, "pilot")
    statements = {clean_key(n.statement) for n in state.pack.notes.values()}
    selected = []
    omitted = {}
    for row, x, r in zip(rows, fragments, results, strict=True):
        uid = news_draw.identifier(part, r["key"])
        if uid not in issued:
            continue
        observation = news_changes.observation(row, x, r)
        phrase = observation.note.statement
        if SUBJECT.match(phrase):
            omitted[uid] = "unclear-subject"
        elif clean_key(phrase) in statements:
            omitted[uid] = "repeated-claim"
        else:
            selected.append(receipt(part, observation, r, issued))
            statements.add(clean_key(phrase))
    data = b"".join(canonical(record) + b"\n" for record in selected)
    manifest, entries = forward(part, state, data, omitted, report)
    raw = canonical(manifest) + b"\n"
    test = attach(state, entries, digest(canonical([FORMAT, state.pack.revision, digest(raw)])))
    source, seal = raw_files(part)
    if write:
        source.parent.mkdir(parents=True, exist_ok=True)
        same_or_new(source, data)
        same_or_new(seal, raw)
    check(source.read_bytes() == data and seal.read_bytes() == raw, "Historical release mismatch")
    public = replay(state, part)
    check(public.pack.revision == test.pack.revision, "Public and private replay differ")
    print(
        part,
        manifest["additions"],
        manifest["games"],
        manifest["first"],
        manifest["readings"],
        public.pack.revision,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("part", choices=news_screen.COHORTS)
    cli.add_argument("--write", action="store_true")
    cli.add_argument("--public", action="store_true")
    args = cli.parse_args()
    if args.public:
        check(not args.write, "Public replay is read only")
        state = load(parent(), args.part)
        print(args.part, state.pack.revision, len(state.pack.changes))
    else:
        stage(args.part, write=args.write)
