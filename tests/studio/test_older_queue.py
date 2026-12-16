"""Exercise the supplementary Steam queue with invented examples and local files only."""

import csv
import json
from collections import Counter
from types import SimpleNamespace

import pytest

from funatlas.studio.sources import Span
from research.data_recovery import older_queue as queue
from scripts.studio.field import older_capture as capture

PLAIN = "The blue wooden lighthouse stands on a narrow strip of sandy coastline."
LONG = "The scene of the tiny lighthouse against the faraway mountains looks picturesque at sunset."
ACTION = "When I spend my last coin to buy a card, I lose the next turn."
PREFIX = "Café ☕\n"
TIME = capture.LIMIT - 100


def review(text, identifier=1, *, edited=False):
    return dict(
        text=text,
        channel="review",
        language="english",
        recommended=True,
        early=False,
        sha256=capture.digest(text),
        dedup=capture.digest(f"17/{identifier}"),
        created=TIME,
        updated=TIME + int(edited),
    )


def test_ranked_safe_windows_and_exact_bytes():
    prior = queue.Mask()
    body = PREFIX + LONG + "\n" + ACTION
    reason, (passage, span, score) = queue._select(review(body), prior, queue.Mask())
    assert reason == "eligible" and passage == ACTION and score > 0
    assert span.start == len((PREFIX + LONG + "\n").encode()) and span.check(body.encode())
    prior.reserve(ACTION.upper(), capture.digest(ACTION.upper()))
    reason, (passage, span, score) = queue._select(review(body), prior, queue.Mask())
    assert reason == "eligible" and passage == LONG and score == 0
    unsafe = ACTION[:-1] + " #untrusted\n" + LONG[:-1] + " discord\n" + PLAIN
    assert queue._select(review(unsafe), prior, queue.Mask())[1][0] == PLAIN
    assert (
        queue._select(review(ACTION[:-1] + " #untrusted"), prior, queue.Mask())[0]
        == "no_safe_passage"
    )
    prior.reserve(LONG, capture.digest(LONG))
    assert queue._select(review(body), prior, queue.Mask()) == ("no_novel_passage", None)


def test_all_archived_rows_masked_before_first_selection(tmp_path):
    # A row lost in title-level deduplication can carry another ID or an alternate text.
    original = review(PREFIX + PLAIN, edited=True)
    rows = [original, review(original["text"], 2), review(LONG, 1)]
    (tmp_path / "recent.json").write_text("{}")
    pages = []
    for name in ("patch", "en-recent", "zh-recent"):
        page = dict(
            app=17, until=capture.LIMIT, stream=name, records=rows if name == "en-recent" else []
        )
        (tmp_path / f"{name}.json").write_bytes(capture.encode(page))
    old = queue.Mask()
    notes = {
        original["sha256"]: [
            Span(
                start=len(PREFIX.encode()),
                end=len(original["text"].encode()),
                sha256=capture.digest(PLAIN),
            )
        ]
    }
    queue._archive_app(tmp_path, 17, pages, old, queue.draw.History(), notes)
    assert len(pages) == 3 and len(old.ids) == 2 and not notes
    for row, expected in (
        (review(ACTION, 2), "prior_id"),
        (review(LONG, 3), "prior_exact"),
        (review(PLAIN.upper(), 4), "prior_normalized"),
        (review(original["text"].upper(), 5), "prior_normalized"),
    ):
        assert queue._select(row, old, queue.Mask()) == (expected, None)


def test_supplementary_overlap_reserves_both_identity_and_text():
    prior, seen = queue.Mask(), queue.Mask()
    assert queue._select(review(PLAIN, edited=True), prior, seen)[0] == "edited"
    assert queue._select(review(LONG, 1), prior, seen)[0] == "repeat_id"
    assert queue._select(review(LONG, 2), prior, seen)[0] == "repeat_exact"
    assert queue._select(review(ACTION, 2), prior, seen)[0] == "repeat_id"
    assert queue._select(review(PLAIN.upper(), 3), prior, seen)[0] == "repeat_normalized"


def raw(text, number, lang="english", updated=TIME):
    return dict(
        review=text,
        recommendationid=str(number),
        timestamp_created=TIME,
        timestamp_updated=updated,
        language=lang,
        voted_up=bool(number % 2),
    )


@pytest.fixture
def fixture(tmp_path, monkeypatch):
    # Two streams of one game straddle a second game. A third title has no stream at all.
    monkeypatch.setattr(queue, "PRIVATE", capture.folder(tmp_path / "private"))
    monkeypatch.setattr(queue, "PUBLIC", tmp_path / "summary.json")
    monkeypatch.setattr(capture, "ROOT", capture.folder(tmp_path / "capture"))
    games = {
        app: dict(genre="puzzle", retained_docs=depth) for app, depth in ((17, 0), (23, 2), (24, 0))
    }
    pack = SimpleNamespace(
        sources={},
        games={17: SimpleNamespace(key="lamp")},
        genres={app: "puzzle" for app in games},
        catalog={app: SimpleNamespace(title=f"Game {app}", status="released") for app in games},
    )
    streams = []
    for n, (app, language, rows) in enumerate(
        (
            (
                17,
                "english",
                [
                    raw(PREFIX + ACTION, 1),
                    raw(LONG, 2),
                    raw(PLAIN, 3, updated=TIME + 1),
                    raw("too short", 4),
                    raw("updated after cutoff", 5, updated=capture.LIMIT + 2),
                ],
            ),
            (
                23,
                "english",
                [raw(PLAIN, 3), raw(ACTION.upper(), 4), raw(PLAIN.replace("blue", "gold"), 5)],
            ),
            (17, "schinese", [raw("An unfamiliar landscape on a clear afternoon.", 8, "schinese")]),
        ),
        1,
    ):
        path = tmp_path / f"origin-{n}.json"
        path.write_text(str(n))
        stream = SimpleNamespace(
            app=app,
            language=language,
            ordinal=n,
            genre=games[app]["genre"],
            depth=games[app]["retained_docs"],
            min_created=TIME,
            page_sha256=queue.file_hash(path),
            recent_path=lambda p=path: p,
        )
        streams.append(stream)
        payload = capture.encode({"response": {"reviews": rows, "cursor": "stop"}})
        capture.collect(capture.ROOT, [stream], capture.MAX_PAGES, lambda _, data=payload: data)
    monkeypatch.setattr(queue, "TOTAL", len(streams))
    monkeypatch.setattr(queue, "_state", lambda: pack)
    monkeypatch.setattr(queue, "_prior", lambda _: (queue.Mask(), Counter({23: 5})))
    monkeypatch.setattr(queue.pagination, "frame", lambda: streams)
    monkeypatch.setattr(queue.pagination, "_games", lambda: games)
    monkeypatch.setattr(queue, "_replay_inputs", lambda: (pack, streams))
    return streams


def test_prefix_full_replay_and_release_counts(fixture):
    prefix, full = queue.queue_path(1), queue.queue_path()
    report = queue.build(1)
    assert report["received"] == 5 and report["eligible"] == 2 and not prefix.exists()
    assert queue.build(1, write=True) == queue.build(1, verify=True) == report
    assert not queue.PUBLIC.exists() and not prefix.stat().st_mode & 0o077
    frozen = prefix.read_bytes()
    result = queue.build(write=True)
    assert result == queue.build(3, verify=True) == queue.build(write=True)
    assert full.read_bytes().startswith(frozen) and frozen == prefix.read_bytes()
    assert result["eligible"] == 4 and result["games"] == 2
    assert result["zero_start"] == result["new_zero"] == result["new_games"] == 1
    assert result["pages"] == result["streams"] == 3
    assert result["distribution"] == {"english": 3, "schinese": 1}
    assert result["received"] == sum(result["totals"].values()) == 9
    assert result["totals"] == result["reasons"]["puzzle"]
    for key in ("out-of-window", "edited", "no_safe_passage", "repeat_exact", "repeat_normalized"):
        assert result["totals"][key] == 1
    assert queue.file_hash(full) == result["queue"]
    assert json.loads(full.with_suffix(".json").read_bytes()) == result
    assert json.loads(queue.PUBLIC.read_bytes()) == result
    table = queue.PUBLIC.with_suffix(".tsv")
    assert queue.file_hash(table) == result["tsv_sha256"]
    rows = list(csv.DictReader(table.read_text().splitlines(), delimiter="\t"))
    assert [r["eligible"] for r in rows] == ["3", "1", "0"]
    for marker in (ACTION, LONG, "Game 17", "dedup", "locator", "page_sha256"):
        assert marker not in queue.PUBLIC.read_text() + table.read_text()
    items = list(queue.read_lines(full))
    assert [r["priority"] for r in items] == [1, 2, 3, 4]
    assert [r["rank"] for r in items] == [1, 2, 1, 3]
    assert [r["starting"] for r in items] == [0, 0, 2, 0]
    assert [r["sample"] for r in items] == ["en-up", "en-down", "en-up", "zh-down"]
    assert [queue.replay(r).game for r in items] == ["lamp", "lamp", "g23", "lamp"]
    assert "dedup" not in full.read_text()


@pytest.mark.parametrize(
    "field,value",
    [
        ("title", "Game 23"),
        ("app", 23),
        ("sample", "en-down"),
        ("score", 0),
        ("passage", LONG),
        ("source.game", "g17"),
        ("span.start", 0),
        ("locator.record", 0),
        ("locator.page", 2),
        ("locator.ordinal", 2),
        ("locator.page_sha256", "0" * 64),
    ],
)
def test_replay_rejects_misbound_rows(fixture, field, value):
    queue.build(1, write=True)
    item = next(queue.read_lines(queue.queue_path(1)))
    name, _, nested = field.partition(".")
    if nested:
        item[name][nested] = value
    else:
        item[name] = value
    with pytest.raises(ValueError):
        queue.replay(item)


def test_changed_prefix_missing_and_extraneous_pages_fail_closed(fixture):
    queue.build(1, write=True)
    frozen = queue.queue_path(1).read_bytes()
    first = capture.page_path(capture.ROOT, fixture[0], 1)
    page = capture.load(first)
    page["origin"]["next"] = "different"
    first.write_bytes(capture.encode(page))
    with pytest.raises(ValueError, match="prefix"):
        queue.build(write=True)
    assert queue.queue_path(1).read_bytes() == frozen and not queue.queue_path().exists()
    capture.exclusive(capture.page_path(capture.ROOT, fixture[2], 2), b"{}")
    with pytest.raises(ValueError, match="extra page"):
        queue.build()
    capture.page_path(capture.ROOT, fixture[2], 1).unlink()
    with pytest.raises(ValueError, match="incomplete"):
        queue.build()


def test_frozen_queue_is_never_repaired_or_replaced(fixture):
    queue.build(write=True)
    full = queue.queue_path()
    full.write_bytes(b"changed")
    with pytest.raises(ValueError, match="Changed private queue"):
        queue.build(verify=True)
    with pytest.raises(ValueError, match="Different frozen artifact"):
        queue.build(write=True)
    assert full.read_bytes() == b"changed"
    for n in (0, -1, 4, True, 3.0):
        with pytest.raises(ValueError, match="prefix"):
            queue.build(n)


def test_three_pages_with_inclusive_boundary_rows_and_rejections(fixture, monkeypatch, tmp_path):
    monkeypatch.setattr(capture, "ROOT", capture.folder(tmp_path / "deep"))
    stream = fixture[0]
    first = raw(ACTION, 1)
    second = raw(LONG, 2)
    last = raw(PLAIN, 3)
    rejected = raw("late edit", 4, updated=capture.LIMIT + 1)
    batches = iter(
        (
            ([first] * 100, "one"),
            ([first] + [second] * 99, "two"),
            ([rejected, last], "unused"),
        )
    )

    def local(_):
        rows, cursor = next(batches)
        return capture.encode({"response": {"reviews": rows, "cursor": cursor}})

    capture.collect(capture.ROOT, [stream], 3, local)
    summary = queue.build(1, write=True)
    assert summary["received"] == 202 and summary["pages"] == summary["eligible"] == 3
    assert summary["totals"]["repeat_id"] == 198 and summary["totals"]["out-of-window"] == 1
    items = list(queue.read_lines(queue.queue_path(1)))
    assert [r["locator"]["page"] for r in items] == [1, 2, 3]
    assert [r["locator"]["record"] for r in items] == [1, 2, 1]
    assert all(queue.replay(r).game == "lamp" for r in items)
    mid = capture.page_path(capture.ROOT, stream, 2)
    data = capture.load(mid)
    data["origin"]["next"] = "changed"
    mid.write_bytes(capture.encode(data))
    with pytest.raises(ValueError, match="page binding"):
        queue.replay(items[-1])


def test_reject_insecure_output_files_and_unknown_dispositions(fixture, tmp_path):
    link = queue.queue_path()
    link.symlink_to(tmp_path / "external")
    with pytest.raises(ValueError, match="Unsafe output path"):
        queue.build(write=True)
    assert not link.exists()
    path = capture.page_path(capture.ROOT, fixture[0], 1)
    page = capture.load(path)
    page["rejected"] = {"unrecognized": 1}
    path.write_bytes(capture.encode(page))
    with pytest.raises(ValueError, match="acquisition dispositions"):
        queue.build(1)
