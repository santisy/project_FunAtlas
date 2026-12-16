"""Synthetic public observations and audit results for the offline interaction projection."""

import json
from collections import Counter
from dataclasses import replace
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from funatlas.studio import interactions
from funatlas.studio.catalog import Topic
from funatlas.studio.pack import Pack
from funatlas.studio.records import Experience, Note, Screening
from funatlas.studio.snapshot import encode
from funatlas.studio.sources import Game, Plan, Source, Span
from research.data_recovery import link_bundle as builder
from research.data_recovery.receipts import canonical, digest

DATE = datetime(2025, 1, 1, tzinfo=UTC)
CASES = (
    (
        "One player says that in the café, picking a fig sometimes reveals a second tray.",
        "picking a fig",
        "sometimes reveals a second tray",
        "system",
    ),
    (
        "One player felt less rushed after opening the bakery.",
        "opening the bakery",
        "felt less rushed",
        "feeling",
    ),
    (
        "One player skipped a turn because the queue was full.",
        "the queue was full",
        "skipped a turn",
        "behavior",
    ),
)


def bounds(statement, text):
    start = statement.index(text)
    return [start, start + len(text)]


def corpus(*, repeat=None):
    game = Game(key="g42", app_id=42, name="Fig", alias="Fig", news_before=DATE.date())
    plan = Plan(
        pack="deckbuilding-v04",
        cutoff=DATE,
        languages=["english"],
        reviews_per_language=1,
        announcements_per_game=1,
        games=[game],
    )
    pack = Pack(
        revision=digest(b"review and news"),
        plan=plan,
        games={42: game},
        topics={"shop": Topic(id="shop", en="Shop", terms=["shop"], scan="shop")},
        facets={},
        catalog={},
        fetched={},
        sources={},
        notes={},
        changes={},
        proposals={},
        studies={},
        apps={},
        candidates={},
        anchors={42: []},
    )
    entries = []
    for i, (statement, cue, result, kind) in enumerate(CASES):
        document = digest(f"document-{0 if repeat == 'document' else i}".encode())
        passage = digest(f"passage-{0 if repeat == 'passage' else i}".encode())
        source = Source(
            key=f"g42-r{document[:14]}",
            game=game.key,
            channel="review",
            language="english",
            created=1_730_000_000,
            updated=1_730_000_000,
            sha256=document,
            nbytes=512,
            fetched=DATE,
        )
        key = f"{source.key}-{passage[:10]}"
        pack.sources[source.key] = source
        pack.apps[key] = 42
        pack.anchors[42].append(key)
        pack.notes[key] = Note(
            key=key,
            source=source.key,
            digest=document,
            span=Span(start=10, end=130, sha256=passage),
            kind="report",
            topics=["shop"],
            statement=statement,
            limit="A single account from an unknown version.",
            experience=Experience(
                mechanic="shop queue", stance="unassessed", review="model-checked"
            ),
        )
        pack.screening[key] = Screening(
            stage="backfill",
            sample="en-up",
            appraisal_disputed=False,
            appraisal_unsupported=True,
            final_request_sha256=digest(f"screen-{i}".encode()),
            assistant_checks=("backfill-review",),
        )
        entries.append(
            dict(
                key=key,
                statement_sha256=digest(statement.encode()),
                document=document,
                passage=passage,
                request=digest(f"request-{i}".encode()),
                review=digest(f"review-{i}".encode()),
                link=dict(cue=bounds(statement, cue), result=bounds(statement, result), type=kind),
            )
        )
    return pack, entries


def audited(stage, rows):
    entries = {row["key"]: row for row in rows}
    types = Counter(row["link"]["type"] for row in rows)
    return dict(
        stage=stage,
        index=digest(b"".join(canonical(entries[k]) + b"\n" for k in sorted(entries))),
        counts=dict(published=len(entries)),
        types={kind: types[kind] for kind in ("system", "behavior", "feeling")},
    ), entries


@pytest.fixture
def release(monkeypatch):
    pack, rows = corpus()
    studies = {"remainder": rows[1::-1], "depth": [], "census-depth": [rows[2]]}
    order = ["breadth-a", "alternate", *studies]
    seen = []
    base = replace(pack, revision=digest(b"review"))

    def public(stage, final):
        assert final is pack
        seen.append(stage)
        return audited(stage, studies[stage])

    def news(state, through):
        assert state.pack is base and through == "confirmation"
        return SimpleNamespace(pack=pack, high_water={})

    monkeypatch.setattr(builder, "public", public)
    monkeypatch.setattr(builder.edition, "read", lambda name: (dict(revision=base.revision), order))
    monkeypatch.setattr(builder.edition, "load", lambda name: SimpleNamespace(pack=base))
    monkeypatch.setattr(builder.news_edition, "load", news)
    return SimpleNamespace(pack=pack, rows=rows, studies=studies, order=order, seen=seen)


def stage(folder, *, write=True):
    return builder.prepare("fixture", "confirmation", folder, write=write)


def test_complete_replay_is_deterministic_and_retains_the_original_account(tmp_path, release):
    pack = release.pack
    before = pack.notes.copy(), pack.screening.copy(), pack.apps.copy()
    report = stage(tmp_path)
    assert release.seen == report["stages"] == list(release.studies)
    assert report["published"] == 3 and report["types"] == dict(system=1, behavior=1, feeling=1)
    path = tmp_path / interactions.FILENAME
    assert list(tmp_path.iterdir()) == [path]
    raw = path.read_bytes()
    assert digest(raw) == report["sha256"]
    hints = interactions.load(pack, tmp_path, pin=report["sha256"])
    assert list(hints) == sorted(pack.notes)
    for key, (statement, cue, result, kind) in zip(pack.notes, CASES, strict=True):
        note = pack.notes[key]
        assert hints[key] == interactions.Hint(
            key=key, cue=cue, result=result, type=kind, statement=statement, limit=note.limit
        )
        assert all(text.encode() not in raw for text in (statement, note.limit, cue, result))
    assert all(row["request"].encode() not in raw for row in release.rows)
    assert before == (pack.notes, pack.screening, pack.apps)
    release.studies["remainder"].reverse()
    assert stage(tmp_path, write=False) == stage(tmp_path) == report
    assert raw == path.read_bytes()


def test_completed_empty_study_is_distinct_from_no_prospective_study(tmp_path, release):
    release.order[:] = ["breadth-a", "depth"]
    report = stage(tmp_path)
    assert report["published"] == 0
    assert interactions.load(release.pack, tmp_path, pin=report["sha256"]) == {}
    release.order.remove("depth")
    with pytest.raises(ValueError, match="no prospective"):
        stage(tmp_path)


def test_packaged_pin_is_required_and_cannot_be_overridden(tmp_path, release, monkeypatch):
    report = stage(tmp_path)
    monkeypatch.setattr(interactions, "BUNDLE", tmp_path)
    monkeypatch.setattr(interactions, "BUNDLE_SHA256", None)
    with pytest.raises(ValueError, match="Stage and pin"):
        stage(tmp_path)
    with pytest.raises(ValueError, match="not pinned"):
        interactions.load(release.pack, tmp_path, pin=report["sha256"])
    monkeypatch.setattr(interactions, "BUNDLE_SHA256", report["sha256"])
    assert len(interactions.load(release.pack)) == 3
    assert stage(tmp_path, write=False) == report
    release.studies["census-depth"].clear()
    with pytest.raises(ValueError, match="Stage and pin"):
        stage(tmp_path)
    with pytest.raises(ValueError, match="not pinned"):
        interactions.load(release.pack, pin="0" * 64)


def test_installer_hardlink_requires_the_packaged_digest(tmp_path, release, monkeypatch):
    folder = tmp_path / "wheel"
    report = stage(folder)
    cached = tmp_path / "cache-copy"
    cached.hardlink_to(folder / interactions.FILENAME)
    assert cached.stat().st_nlink == 2
    with pytest.raises(ValueError, match="Invalid interaction file"):
        interactions.load(release.pack, folder, pin=report["sha256"])
    monkeypatch.setattr(interactions, "BUNDLE", folder)
    monkeypatch.setattr(interactions, "BUNDLE_SHA256", report["sha256"])
    assert len(interactions.load(release.pack)) == 3
    with pytest.raises(ValueError, match="Unexpected file"):
        stage(folder)
    cached.write_bytes(cached.read_bytes() + b" ")
    with pytest.raises(ValueError, match="digest mismatch"):
        interactions.load(release.pack)


@pytest.mark.parametrize(
    "case", ["key", "statement_sha256", "document", "passage", "review", "extra"]
)
def test_inconsistent_public_admission_cannot_replace_a_good_bundle(tmp_path, release, case):
    stage(tmp_path)
    path = tmp_path / interactions.FILENAME
    before = path.read_bytes()
    row = release.rows[0]
    row[case] = row["request"] if case == "review" else "f" * 64
    with pytest.raises(ValueError, match=r"unbound|Invalid public"):
        stage(tmp_path)
    assert path.read_bytes() == before


def test_duplicate_stages_and_cross_stage_notes_are_rejected(tmp_path, release):
    release.order.append("depth")
    with pytest.raises(ValueError, match="Repeated interaction stage"):
        stage(tmp_path)
    release.order.pop()
    release.studies["depth"].append(release.rows[0])
    with pytest.raises(ValueError, match="Repeated or unbound"):
        stage(tmp_path)
    release.studies["depth"].clear()
    release.rows[2]["review"] = release.rows[0]["request"]
    with pytest.raises(ValueError, match="Repeated or unbound"):
        stage(tmp_path)


def test_incomplete_audit_never_silently_reduces_the_projection(tmp_path, release, monkeypatch):
    def incomplete(stage_name, pack):
        if stage_name == "depth":
            raise ValueError("Missing audit")
        return audited(stage_name, release.studies[stage_name])

    monkeypatch.setattr(builder, "public", incomplete)
    with pytest.raises(ValueError, match="Missing audit"):
        stage(tmp_path)
    assert not (tmp_path / interactions.FILENAME).exists()


@pytest.mark.parametrize("case", ["stage", "index", "counts", "types"])
def test_public_report_must_match_the_index(tmp_path, release, case, monkeypatch):
    report, rows = audited("remainder", release.rows)
    report[case] = {"published": 5}
    monkeypatch.setattr(builder, "public", lambda stage, pack: (report, rows))
    with pytest.raises(ValueError, match=r"audit|totals"):
        stage(tmp_path)


@pytest.mark.parametrize("repeat", ["document", "passage"])
def test_repeated_source_rejected_even_with_different_note_keys(tmp_path, repeat, monkeypatch):
    pack, rows = corpus(repeat=repeat)
    monkeypatch.setattr(builder, "public", lambda stage, pack: audited(stage, rows))
    raw = encode(builder.projection(pack, ["depth"]))
    (tmp_path / interactions.FILENAME).write_bytes(raw)
    with pytest.raises(ValueError, match="Repeated"):
        interactions.load(pack, tmp_path, pin=digest(raw))


@pytest.mark.parametrize(
    "case", ["statement", "limit", "span", "digest", "source", "screen", "missing", "edition"]
)
def test_stale_account_metadata_does_not_resolve(tmp_path, release, case):
    pin = stage(tmp_path)["sha256"]
    pack = release.pack
    key = release.rows[0]["key"]
    note = pack.notes[key]
    if case == "edition":
        pack = replace(pack, revision=digest(b"newer"))
    elif case == "missing":
        del pack.notes[key]
    elif case == "source":
        source = pack.sources[note.source]
        pack.sources[note.source] = source.model_copy(update={"nbytes": 110})
    elif case == "screen":
        pack.screening[key] = pack.screening[key].model_copy(update={"stage": "steam"})
    else:
        changed = dict(
            statement=note.statement + " Extra words.",
            limit="New scope.",
            span=note.span.model_copy(update={"start": 9}),
            digest="0" * 64,
        )
        pack.notes[key] = note.model_copy(update={case: changed[case]})
    with pytest.raises(ValueError, match=r"source|binding|original edition|screened"):
        interactions.load(pack, tmp_path, pin=pin)


@pytest.mark.parametrize(
    "case", ["negative", "beyond", "trim", "split", "actor", "overlap", "repeat"]
)
def test_highlights_must_be_two_whole_unique_phrases(tmp_path, release, case):
    row = release.rows[0]
    link = row["link"]
    cue = link["cue"]
    if case == "negative":
        cue[0] = -10
    elif case == "beyond":
        link["result"][1] = 450
    elif case == "trim":
        cue[0] -= 1
    elif case == "split":
        cue[0] += 1
    elif case == "actor":
        link["cue"] = [0, 10]
    elif case == "overlap":
        link["result"] = cue
    else:
        key = row["key"]
        note = release.pack.notes[key]
        statement = note.statement + " Also picking a fig."
        release.pack.notes[key] = note.model_copy(update={"statement": statement})
        row["statement_sha256"] = digest(statement.encode())
    with pytest.raises(ValueError, match=r"highlight|outside"):
        stage(tmp_path)
    assert not (tmp_path / interactions.FILENAME).exists()


@pytest.mark.parametrize(
    "case",
    [
        "bool",
        "type",
        "unknown",
        "duplicate",
        "reordered",
        "rebound",
        "extra-field",
        "spaces",
        "stage",
    ],
)
def test_malformed_bundles_fail_even_with_new_pins(tmp_path, release, case):
    stage(tmp_path)
    path = tmp_path / interactions.FILENAME
    data = json.loads(path.read_bytes())
    entries = data["entries"]
    if case == "bool":
        entries[0]["link"]["cue"][0] = False
    elif case == "type":
        entries[0]["link"]["type"] = "prediction"
    elif case == "unknown":
        entries[0]["key"] = "absent"
    elif case == "duplicate":
        entries.insert(0, entries[0])
    elif case == "reordered":
        entries.reverse()
    elif case == "rebound":
        entries[0]["link"] = entries[1]["link"]
    elif case == "extra-field":
        entries[0]["reason"] = "sensitive text"
    elif case == "stage":
        data["audits"] = {"alternate": "0" * 64}
    raw = canonical(data) + (b" \n" if case == "spaces" else b"\n")
    path.write_bytes(raw)
    with pytest.raises(ValueError) as err:
        interactions.load(release.pack, tmp_path, pin=digest(raw))
    assert "sensitive text" not in str(err.value)


def test_missing_or_unsafe_files_and_unpinned_staging(tmp_path, release, monkeypatch):
    folder = tmp_path / "stage"
    with pytest.raises(ValueError, match="Cannot read"):
        stage(folder, write=False)
    pin = stage(folder)["sha256"]
    alias = tmp_path / "alias"
    alias.symlink_to(folder, target_is_directory=True)
    with pytest.raises(ValueError, match="without links"):
        interactions.load(release.pack, alias, pin=pin)
    with pytest.raises(ValueError, match="Unexpected interaction directory"):
        stage(alias)
    for bad in (None, "f" * 64):
        with pytest.raises(ValueError, match=r"pinned|digest"):
            interactions.load(release.pack, folder, pin=bad)
    path = folder / interactions.FILENAME
    monkeypatch.setattr(interactions, "MAX_BYTES", path.stat().st_size - 1)
    with pytest.raises(ValueError, match="Oversized"):
        interactions.load(release.pack, folder, pin=pin)
    other = tmp_path / "other"
    path.rename(other)
    for create in (path.symlink_to, path.hardlink_to):
        create(other)
        with pytest.raises(ValueError, match="Invalid interaction file"):
            interactions.load(release.pack, folder, pin=pin)
        with pytest.raises(ValueError, match="Unexpected file"):
            stage(folder)
        path.unlink()
    other.rename(path)
    (folder / "unexpected").touch()
    with pytest.raises(ValueError, match="exactly one file"):
        interactions.load(release.pack, folder, pin=pin)
    with pytest.raises(ValueError, match="Unexpected file"):
        stage(folder)
