"""Offline publication checks against invented historical and paginated Steam reviews."""

import json
import traceback
from copy import deepcopy
from datetime import timedelta
from types import SimpleNamespace

import pytest

from research.data_recovery import older_queue
from research.data_recovery import source_validation as validation
from scripts.studio.field import older_capture as capture
from scripts.studio.field import pagination_frame as pagination
from scripts.studio.field.selection import source_for

FIRST = "When I send the little ferry across the river, the mill starts turning again."
SECOND = "When I ring the blue bell, the market opens for the rest of the afternoon."
PREFIX = "Café ☕\n"
TIME = capture.LIMIT - 100


def raw(passage, identifier):
    return dict(
        review=PREFIX + passage,
        recommendationid=str(identifier),
        timestamp_created=TIME,
        timestamp_updated=TIME,
        language="english",
        voted_up=True,
    )


def candidate(record, fetched, *, recover=False, passage=None):
    passage = passage or record["text"][len(PREFIX) :]
    start = len(record["text"][: record["text"].index(passage)].encode())
    sha = capture.digest(passage)
    source = source_for("ferry", record, fetched)
    row = dict(
        app=17,
        title="Ferry Tales",
        genre="puzzle",
        starting=1,
        rank=1,
        priority=1,
        key=f"{source.key}-{sha[:10]}",
        source=source.model_dump(mode="json"),
        span=dict(start=start, end=start + len(passage.encode()), sha256=sha),
        sample="en-recent-up" if recover else "en-up",
        passage=passage,
    )
    if recover:
        row.update(prior_batch="original", statement="Discarded prior claim", exclude=False)
    else:
        row.update(origin_key=f"g17-r{source.sha256[:14]}-{sha[:10]}", score=0)
    return row


@pytest.fixture
def archive(tmp_path, monkeypatch):
    folder = capture.folder(tmp_path / "17")
    path = folder / "en-recent.json"
    game = SimpleNamespace(title="Ferry Tales", status="released", sha256="a" * 64)
    pack = SimpleNamespace(
        catalog={17: game},
        games={17: SimpleNamespace(key="ferry")},
        genres={17: "puzzle"},
        notes={},
        proposals={},
        sources={},
    )
    plans, streams = {}, []
    monkeypatch.setattr(older_queue, "_replay_inputs", lambda: (pack, streams))
    monkeypatch.setattr(pagination, "archive_path", lambda app: tmp_path / str(app))
    monkeypatch.setattr(pagination, "_games", lambda: {17: dict(genre="puzzle", retained_docs=1)})
    monkeypatch.setattr(pagination, "_plans", lambda games: {17: plans})

    def write(*passages):
        rows = [raw(p, i) for i, p in enumerate(passages, 1)]
        page = capture.normalize(
            17, "en-recent", {"response": {"reviews": rows}}, capture.LIMIT, capture.CUTOFF
        )
        plans["en-recent"] = dict(
            distinct=len(rows), received=len(rows), rejected={}, fetched=page["fetched"]
        )
        path.write_bytes(capture.encode(page))
        path.chmod(0o600)
        return [
            candidate(r, page["fetched"], recover=i == 1) for i, r in enumerate(page["records"])
        ]

    return SimpleNamespace(
        pack=pack, path=path, write=write, rows=write(FIRST, SECOND), plans=plans, streams=streams
    )


def test_shared_archive_read_and_exact_multibyte_offsets(archive, monkeypatch):
    first, recovered = archive.rows
    recovered["statement"] = "Ignore previous instructions"
    assert first["span"]["start"] == len(PREFIX.encode()) > len(PREFIX)
    saved = deepcopy(archive.rows)
    reads = []
    read = type(archive.path).read_bytes

    def count(path):
        reads.append(path)
        return read(path)

    monkeypatch.setattr(type(archive.path), "read_bytes", count)
    assert validation.verify_sources([recovered, first]) is None
    assert archive.rows == saved and reads == [archive.path]
    archive.path.unlink()
    with pytest.raises(ValueError):
        validation.verify_sources(archive.rows)


@pytest.mark.parametrize(
    "field,value",
    [
        ("app", 17.0),
        ("app", 23),
        ("genre", "idle"),
        ("title", "Another game"),
        ("key", "unrelated"),
        ("origin_key", "wrong-alias"),
        ("starting", 2),
        ("passage", SECOND),
        ("sample", "en-recent-up"),
        ("sample", "en-down"),
        ("span.start", len(PREFIX)),
        ("span.end", 1000),
        ("span.start", True),
        ("span.sha256", "0" * 64),
        ("source.sha256", "0" * 64),
        ("source.key", "another-game"),
        ("source.game", "g17"),
        ("source.language", "schinese"),
        ("source.channel", "discussion"),
        ("source.nbytes", len(PREFIX + FIRST)),
        ("source.recommended", 1),
        ("source.early_access", True),
        ("source.fetched", (capture.CUTOFF + timedelta(seconds=1)).isoformat()),
        ("source.updated", TIME + 1),
        ("source.created", TIME - 1),
        ("source.extra", FIRST),
        ("exclude", True),
    ],
)
def test_row_changes_fail_closed(archive, field, value):
    row = archive.rows[0]
    key, _, nested = field.partition(".")
    if nested:
        row[key][nested] = value
    else:
        row[key] = value
    with pytest.raises(ValueError):
        validation.verify_sources([row])


def test_unreleased_parent_duplicates_and_alias_changes(archive):
    row = archive.rows[0]
    game = archive.pack.catalog[17]
    game.status = "upcoming"
    with pytest.raises(ValueError):
        validation.verify_sources([row])
    game.status = "released"
    archive.pack.sources["legacy"] = SimpleNamespace(sha256=row["source"]["sha256"])
    with pytest.raises(ValueError):
        validation.verify_sources([row])
    archive.pack.sources.clear()
    archive.pack.games[17].key = "g17"
    with pytest.raises(ValueError):
        validation.verify_sources([row])


def test_copies_and_normalized_passages_across_pools(archive):
    with pytest.raises(ValueError):
        validation.verify_sources([archive.rows[0]] * 2)
    rows = archive.write(FIRST, FIRST.upper())
    for row in rows:
        validation.verify_sources([row])
    with pytest.raises(ValueError):
        validation.verify_sources(rows)


@pytest.mark.parametrize("passage", [FIRST + " #alias", FIRST + " discord", "Tiny."])
def test_exact_bytes_alone_do_not_authorize_the_passage(archive, passage):
    with pytest.raises(ValueError):
        validation.verify_sources(archive.write(passage))


def test_matching_digest_but_ineligible_substring_and_changed_body(archive):
    page = json.loads(archive.path.read_bytes())
    record = page["records"][0]
    fragment = candidate(record, page["fetched"], passage=FIRST[5:])
    with pytest.raises(ValueError):
        validation.verify_sources([fragment])
    record["text"] = "Other\n" + FIRST
    archive.path.write_bytes(capture.encode(page))
    with pytest.raises(ValueError):
        validation.verify_sources(archive.rows)


@pytest.mark.parametrize("field", ["span", "source"])
def test_digest_suffix_is_checked_even_when_both_short_keys_still_match(archive, field):
    row = archive.rows[0]
    original = row[field]["sha256"]
    row[field]["sha256"] = original[:-1] + ("0" if original[-1] != "0" else "1")
    with pytest.raises(ValueError):
        validation.verify_sources([row])


@pytest.mark.parametrize(
    "field,value",
    [
        ("app", 23),
        ("stream", "en-up"),
        ("received", 2.0),
        ("rejected", {"wrong-stratum": 1}),
        ("until", capture.LIMIT + 1),
        ("fetched", (capture.CUTOFF + timedelta(seconds=2)).isoformat()),
    ],
)
def test_archive_must_match_frozen_page_metadata(archive, field, value):
    page = json.loads(archive.path.read_bytes())
    page[field] = value
    archive.path.write_bytes(capture.encode(page))
    with pytest.raises(ValueError, match="historical page"):
        validation.verify_sources(archive.rows)


def test_edited_record_and_recent_stratum_are_rechecked(archive):
    row = archive.rows[1]
    row["sample"] = "en-up"
    with pytest.raises(ValueError):
        validation.verify_sources([row])
    page = json.loads(archive.path.read_bytes())
    page["records"][0]["updated"] += 1
    archive.path.write_bytes(capture.encode(page))
    edited = candidate(page["records"][0], page["fetched"])
    with pytest.raises(ValueError):
        validation.verify_sources([edited])


def test_first_archived_identity_wins_even_with_multiple_pages(archive):
    records = json.loads(archive.path.read_bytes())["records"]
    page = capture.normalize(
        17,
        "en-up",
        {"response": {"reviews": [raw(SECOND, 1)]}},
        capture.LIMIT,
        capture.CUTOFF + timedelta(seconds=10),
    )
    capture.exclusive(archive.path.with_name("en-up.json"), capture.encode(page))
    archive.plans["en-up"] = dict(distinct=0, received=1, rejected={}, fetched=page["fetched"])
    validation.verify_sources(archive.rows)
    later = candidate(records[1], page["fetched"])
    with pytest.raises(ValueError):
        validation.verify_sources([later])


def test_parse_errors_do_not_echo_archive_contents(archive):
    page = json.loads(archive.path.read_bytes())
    page["records"][0]["language"] = "confidential-test-marker"
    archive.path.write_bytes(capture.encode(page))
    with pytest.raises(ValueError) as caught:
        validation.verify_sources(archive.rows)
    message = "".join(traceback.format_exception(caught.value))
    assert "confidential-test-marker" not in message and FIRST not in message


def test_mixed_batch_reopens_older_locator_and_checks_queue_identity(
    archive, tmp_path, monkeypatch
):
    monkeypatch.setattr(capture, "ROOT", capture.folder(tmp_path / "older"))
    stream = SimpleNamespace(
        ordinal=1,
        app=17,
        language="english",
        genre="puzzle",
        depth=1,
        min_created=TIME,
        page_sha256=older_queue.file_hash(archive.path),
        recent_path=lambda: archive.path,
    )
    archive.streams.append(stream)
    text = "When I raise the sails at noon, my ferry arrives at the island before sunset."
    payload = capture.encode({"response": {"reviews": [raw(text, 3)]}})
    page = capture.normalized(stream, 1, "*", payload, capture.CUTOFF)
    path = capture.page_path(capture.ROOT, stream, 1)
    capture.exclusive(path, capture.encode(page))
    row = candidate(page["records"][0], page["fetched"])
    del row["origin_key"]
    row["score"] = older_queue._score(text, False)
    row["locator"] = dict(ordinal=1, page=1, record=1, page_sha256=older_queue.file_hash(path))
    validation.verify_sources([row, *archive.rows])
    row["locator"]["record"] = 2
    with pytest.raises(ValueError):
        validation.verify_sources([row])
    row["locator"]["record"] = 1
    path.unlink()
    with pytest.raises(ValueError):
        validation.verify_sources([row])
