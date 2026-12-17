"""Bind replayed editions, pre-existing decisions and blinded readings for an offline report."""

from collections import Counter
from pathlib import Path

from funatlas.studio.discovery import cite
from research.evidence_loop import score
from research.evidence_loop.editions import HERE as ARCHIVE
from research.evidence_loop.flow import read_grades
from research.evidence_loop.holdout import REPORT, sample
from research.evidence_loop.meter import read
from research.evidence_loop.sensitivity import panel as challenge

from . import (
    answer_replay,
    attrition,
    consumer,
    continuity_check,
    design_review,
    edition_score,
    handoff_trial,
    score_search,
    transfer_check,
    transfer_score,
)
from .panel import HERE, sha


def check(ok, message):
    if not ok:
        raise ValueError(message)


def validate(root: Path):
    """Verify collection boundaries and every archived reading before decoding assignments."""
    for name in ("edition-lock", "transfer-lock", "consumer-lock", "design-lock", "handoff-lock"):
        lock = read(HERE / f"{name}.json")
        for path, expected in (lock.get("method") or lock["files"]).items():
            check(sha((HERE / path).read_bytes()) == expected, "Changed method")
    for tag, name in (
        ("consumer", "consumer-lock"),
        ("handoff", "handoff-lock"),
        ("design", "design-lock"),
        ("transfer", "transfer-read"),
        ("edition", "read-lock"),
    ):
        lock = read(HERE / f"{name}.json")
        check(sha(read(root / f"{tag}-seed.json").encode()) == lock["seed"], "Changed alias seed")
        bodies = lock.get("packets", lock.get("panels"))
        for i in range(2) if isinstance(bodies, list) else "ab":
            check(
                sha((root / f"{tag}-{i}/panel.jsonl").read_bytes()) == bodies[i], "Different packet"
            )
    for arm, path, method, data, alg in (
        ("edition", "read-lock", "file", "rankings", "edition_score"),
        ("transfer", "transfer-read", "script", "windows", "transfer_score"),
    ):
        lock = read(HERE / f"{path}.json")
        check(lock[method] == sha((HERE / f"{alg}.py").read_bytes()), "Changed presentation")
        ranked = "editions.json" if arm == "edition" else "transfer-lists.json"
        check(lock[data] == sha((root / ranked).read_bytes()), "Changed consultation lists")
    for rel, digest in read(HERE / "reader-digests.json").items():
        check(sha((root / rel).read_bytes()) == digest, "Unsealed ballot")


def historical(root):
    windows = read(REPORT / "windows.json")
    readers = {}
    for i, (body, mapping) in enumerate(consumer.deal(read(root / "consumer-seed.json"))):
        base = root / f"consumer-{i}"
        check(body == (base / "panel.jsonl").read_bytes(), "Consumer input drift")
        table = consumer.parse(mapping, (base / "answers.tsv").read_bytes(), windows)
        check(not readers.keys() & table.keys(), "Duplicate consumer answer")
        readers.update(table)
    expected, first = challenge()
    second = {
        (r["question"], r["id"]): r["fit"] for r in read_grades(REPORT / "check.tsv", expected)
    }
    return consumer.evaluate(windows, readers, first, second)


def selection(root, w, db, ratings):
    seed = read(root / "handoff-seed.json")
    bodies, _ = handoff_trial.deal(seed, db, w)
    votes = []
    for i, (data, _) in enumerate(bodies):
        folder = root / f"handoff-{i}"
        check((folder / "panel.jsonl").read_bytes() == data, "Unexpected presentation")
        votes.append((folder / "answers.tsv").read_bytes())
    handoff = handoff_trial.score(seed, db, w, votes, ratings)
    old = {q: r["slot"] for q, r in handoff["editions"]["v04"]["cases"].items()}
    repeat = continuity_check.compare(continuity_check.replay(db, w, old), ratings)
    return handoff, repeat


def designs(root):
    output = {}
    for side in "ab":
        folder = root / f"design-{side}"
        raw, mapping = design_review.deal(read(root / "design-seed.json"), side)
        check(raw == (folder / "panel.jsonl").read_bytes(), "Changed design packet")
        choices = design_review.choices(mapping, (folder / "decisions.tsv").read_bytes())
        output[side] = {r: design_review.grade(choices, r) for r in "ab"}
    return output


def notes(db, windows, votes):
    from .transfer_score import identity

    items = {}
    for row in sample("maker", public=True, evaluation=True):
        q = row["id"]
        records = {}
        ranks = {}
        for name, data in windows.items():
            pack = db[name]
            listing = data["cases"][q]
            ranks[name] = {}
            for mode, seq in listing.items():
                refs = []
                for k in seq:
                    key = identity(pack, k)
                    source, first, second = votes[q, key]
                    item = cite(pack, k)
                    check(
                        item.genre == row["genre"]
                        and pack.sources[pack.notes[k].source].channel in {"review", "discussion"},
                        "Wrong citation scope",
                    )
                    value = dict(
                        key=k,
                        game=item.game,
                        statement=item.statement,
                        limit=item.limit,
                        origin=source,
                        first=first,
                        second=second,
                        new=k not in db["v04"].notes,
                    )
                    check(
                        records.setdefault(key, value) == value,
                        "One rating cannot cover two claims",
                    )
                    refs.append(key)
                ranks[name][mode] = refs
        items[q] = dict(
            question=row["question"],
            criterion=row["criterion"],
            genre=row["genre"],
            scope=row["scope"],
            records=records,
            lists=ranks,
        )
    return items


def field_check(db):
    counts = Counter()
    for (_q, k), (_, first, second) in edition_score.window_votes().items():
        if first == second == "direct":
            exp = db["same"].notes[k].experience
            counts["pairs"] += 1
            counts["with_condition"] += int(bool(exp and exp.condition))
            counts["with_response"] += int(bool(exp and exp.response))
            counts["with_both"] += int(bool(exp and exp.condition and exp.response))
            counts["with_neither"] += int(not exp or not (exp.condition or exp.response))
    return dict(counts)


def compile_report(root: Path):
    validate(root)
    history = {}
    for name in ("development", "prospective"):
        folder = ARCHIVE / name
        saved = answer_replay.archive(folder)
        history[name] = {
            r: answer_replay.score(folder, saved, r)
            for r in ("a" if name == "development" else "ab")
        }
    db = transfer_check.editions()
    release = db["v05"]
    test = read(root / "search.json")
    facets = score_search.verify_files(test, release, root)
    window = score_search.window_results(test)
    regular = read(root / "editions.json")
    focused = read(root / "transfer-lists.json")
    ratings = edition_score.merged(root, release, regular)
    base = edition_score.score(regular, ratings, db["v04"])
    handoff, repeat = selection(root, regular, db, ratings)
    votes, control = transfer_score.grade(root, db, focused, ratings)
    for (q, k), v in ratings.items():
        if v[0] == "historical":
            check(cite(db["same"], k) == cite(release, k), "Historical wording drift")
        mark = (q, transfer_score.identity(release, k))
        check(votes.setdefault(mark, v) == v, "Incompatible ratings")
    windows = {**regular, **focused}
    comp = transfer_score.score(db, windows, votes)
    items = notes(db, windows, votes)
    original = {r: score.load(REPORT, "design", r) for r in "ab"}
    raw = {
        r: {arm: {q: row["scores"] for q, row in data.items()} for arm, data in g.items()}
        for r, g in original.items()
    }
    report = dict(
        revisions={key: pack.revision for key, pack in db.items()},
        comparison=comp,
        controls=control,
        release=base,
        selection=handoff,
        revisit=repeat,
        historical=historical(root),
        responses=history,
        windows=window,
        facet=facets,
        fields=field_check(db),
        losses=attrition.summarize(),
        design=designs(root),
        original_design=raw,
    )
    return report, items
