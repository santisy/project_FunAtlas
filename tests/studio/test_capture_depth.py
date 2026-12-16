"""Synthetic historical captures only. No live reader or real passage queue required."""

import csv
import json
from collections import Counter
from types import SimpleNamespace

import pytest

from research.data_recovery import capture_depth as depth
from research.data_recovery import older_queue as queue
from scripts.studio.field import older_capture as capture
from scripts.studio.field import pagination_frame as pagination

TIME = capture.LIMIT - 100
A = "A little bronze carousel turns each time I insert another green coin into the slot."
B = "After harvesting a blue flower I have enough seeds to plant the next row of daisies."
C = "The second bell rings as soon as I rotate the first mirror into the sunlight."
D = "If I move the last square onto the river, the wooden bridge disappears."
E = "I spent the last of my seven tickets on a new striped canopy for the stand."
F = "I traded the stained glass window for three black tiles and a tiny silver spoon."
G = "When I paint the roof purple, the mail carrier brings a letter from the mayor."
H = "I had to wind the brass key twice before the little boat moved upstream."


def raw(text, number, lang="english", updated=TIME):
    return dict(
        review=text,
        recommendationid=str(number),
        timestamp_created=TIME,
        timestamp_updated=updated,
        language=lang,
        voted_up=True,
    )


def old_page(folder, app, stream, rows):
    response = (
        {"appnews": {"appid": app, "count": 0}}
        if stream == "patch"
        else {"response": {"reviews": rows}}
    )
    page = capture.normalize(app, stream, response, capture.LIMIT, capture.CUTOFF)
    path = folder / f"{stream}.json"
    capture.exclusive(path, capture.encode(page))


@pytest.fixture
def fixture(tmp_path, monkeypatch):
    monkeypatch.setattr(queue, "PRIVATE", capture.folder(tmp_path / "queue"))
    monkeypatch.setattr(queue, "PUBLIC", tmp_path / "older-queue.json")
    monkeypatch.setattr(capture, "ROOT", capture.folder(tmp_path / "capture"))
    monkeypatch.setattr(depth, "PUBLIC", tmp_path / "capture-depth.json")
    monkeypatch.setattr(depth, "BASELINE", tmp_path / "review-loss.tsv")
    depth.BASELINE.write_text(
        "app\tgenre\tplan\treceived\tinvalid\toverlap\tcaptured\tretained\n"
        "17\tpuzzle\tlight\t2\t0\t1\t1\t0\n"
        "23\tidle\tdepth\t1\t0\t0\t1\t0\n"
        "24\tidle\tlight\t0\t0\t0\t0\t0\n"
    )
    monkeypatch.setattr(depth, "BASELINE_SHA256", queue.file_hash(depth.BASELINE))
    monkeypatch.setattr(
        depth, "EXPECTED", dict(games=3, received=3, invalid=0, overlap=1, captured=2)
    )
    prior = queue.Mask()
    games = {}
    for app, genre, plan, old in (
        (17, "puzzle", "light", [raw(A, 1), raw(A, 2)]),
        (23, "idle", "depth", [raw(B, 3)]),
        (24, "idle", "light", []),
    ):
        folder = capture.folder(tmp_path / str(app))
        old_page(folder, app, "patch", [])
        old_page(folder, app, "zh-recent", [])
        if app == 17:
            # The second recommendation ID appears only in a vote-filtered page.
            for name in ("en-down", "zh-down", "zh-up"):
                old_page(folder, app, name, [])
            old_page(folder, app, "en-up", old[1:])
        else:
            (folder / "recent.json").write_text("{}")
        old_page(folder, app, "en-recent", old[:1])
        for row in old:
            prior.ids.add(bytes.fromhex(capture.digest(f"{app}/{row['recommendationid']}")))
            prior.reserve(row["review"], capture.digest(row["review"]))
        games[app] = dict(
            genre=genre,
            plan=plan,
            retained_docs=0,
            captured_docs=int(bool(old)),
            unchanged_docs=int(bool(old)),
        )
    pack = SimpleNamespace(
        sources={},
        games={},
        genres={k: g["genre"] for k, g in games.items()},
        catalog={k: SimpleNamespace(title=f"Game {k}", status="released") for k in games},
    )
    streams = []
    for n, (app, language, records) in enumerate(
        (
            (
                17,
                "english",
                [
                    raw(A, 1),
                    raw(C, 2),
                    raw(C, 4),
                    raw(D, 4),
                    raw(E, 5, updated=TIME + 1),
                    raw(B, 6),
                    raw(F, 7),
                    raw("short", 8),
                    raw("late edit", 9, updated=capture.LIMIT + 1),
                ],
            ),
            (23, "english", [raw(F, 7), raw(G, 8)]),
            (
                17,
                "schinese",
                [
                    raw(F, 11, "schinese"),
                    raw(H, 12, "schinese"),
                    raw(E, 13, "schinese"),
                    raw(G, 7, "schinese"),
                ],
            ),
        ),
        1,
    ):
        origin = tmp_path / str(app) / f"{capture.REVERSE[language]}.json"
        stream = SimpleNamespace(
            ordinal=n,
            app=app,
            language=language,
            genre=games[app]["genre"],
            min_created=TIME,
            depth=0,
            page_sha256=queue.file_hash(origin),
            recent_path=lambda p=origin: p,
        )
        streams.append(stream)
        payload = capture.encode({"response": {"reviews": records}})
        page = capture.normalized(stream, 1, "*", payload, capture.CUTOFF)
        capture.exclusive(capture.page_path(capture.ROOT, stream, 1), capture.encode(page))
    monkeypatch.setattr(pagination, "archive_path", lambda app: tmp_path / str(app))
    monkeypatch.setattr(pagination, "_games", lambda: games)
    monkeypatch.setattr(pagination, "frame", lambda: streams)
    monkeypatch.setattr(queue, "TOTAL", len(streams))
    monkeypatch.setattr(queue, "_state", lambda: pack)
    monkeypatch.setattr(queue, "_prior", lambda _: (prior, Counter()))
    return streams


def test_reconcile_local_capture_and_global_queue(fixture):
    queue.build(write=True)
    report = depth.build()
    assert not depth.PUBLIC.exists()
    assert report == depth.build(write=True) == depth.build(verify=True)
    assert json.loads(depth.PUBLIC.read_bytes()) == report
    table = depth.PUBLIC.with_suffix(".tsv")
    assert queue.file_hash(table) == report["tsv_sha256"]
    assert report["complete"] and report["through"] == 3
    total = report["total"]
    assert total["games"] == 3 and total["stream_games"] == total["gaining_games"] == 2
    assert total["received"] == 15 and total["invalid"] == 1
    assert total["duplicate_id"] == 4 and total["changed_id"] == 3
    assert total["body_match"] == 3 and total["added"] == 7
    assert total["added_edited"] == 1 and total["added_unchanged"] == 6
    assert total["eligible"] == 3 and total["eligible_games"] == 2
    assert total["cumulative_received"] == 18 and total["cumulative_overlap"] == 8
    assert total["cumulative_captured"] == 9 and total["cumulative_unchanged"] == 8
    assert report["by_genre"]["puzzle"]["added"] == 5
    assert report["by_genre"]["idle"]["added"] == 2
    rows = list(csv.DictReader(table.read_text().splitlines(), delimiter="\t"))
    assert [r["app"] for r in rows] == ["17", "23", "24"]
    assert [r["eligible"] for r in rows] == ["2", "1", "0"]
    assert [r["cumulative_captured"] for r in rows] == ["6", "3", "0"]
    for marker in (A, F, H, "Game 17", "locator", "dedup", capture.digest(A), capture.digest(F)):
        assert marker not in depth.PUBLIC.read_text() + table.read_text()


def test_private_prefix_frozen_and_public_report_untouched(fixture):
    queue.build(1, write=True)
    prefix = queue.PRIVATE / "capture-depth-1.json"
    report = depth.build(1, write=True)
    assert not report["complete"] and report["total"]["streams"] == 1
    assert not depth.PUBLIC.exists() and not depth.PUBLIC.with_suffix(".tsv").exists()
    assert report == depth.build(1, verify=True)
    for path in (prefix, prefix.with_suffix(".tsv")):
        assert not path.stat().st_mode & 0o077
    frozen = prefix.read_bytes()
    queue.build(write=True)
    depth.build(write=True)
    assert frozen == prefix.read_bytes()
    prefix.write_bytes(b"changed")
    with pytest.raises(ValueError, match="stale"):
        depth.build(1, verify=True)
    with pytest.raises(ValueError, match="stale"):
        depth.build(1, write=True)
    assert prefix.read_bytes() == b"changed"


@pytest.mark.parametrize("target", ["queue", "receipt", "page", "baseline", "historical"])
def test_changed_inputs_block_publication(fixture, target):
    queue.build(write=True)
    path = queue.queue_path()
    if target == "queue":
        path.write_bytes(path.read_bytes() + b"\n")
    elif target == "receipt":
        receipt = json.loads(path.with_suffix(".json").read_bytes())
        receipt["totals"]["eligible"] += 1
        path.with_suffix(".json").write_bytes(queue.canonical(receipt) + b"\n")
    elif target == "page":
        path = capture.page_path(capture.ROOT, fixture[0], 1)
        page = capture.load(path)
        page["records"][0]["sha256"] = "0" * 64
        path.write_bytes(capture.encode(page))
    elif target == "baseline":
        depth.BASELINE.write_bytes(depth.BASELINE.read_bytes() + b"\n")
    else:
        # An ID excluded only by an earlier matching body still belongs in the mask.
        path = fixture[0].recent_path().with_name("en-up.json")
        page = capture.load(path)
        page["records"][0]["dedup"] = "X" * 64
        path.write_bytes(capture.encode(page))
    with pytest.raises(ValueError):
        depth.build(write=True)
    assert not depth.PUBLIC.exists() and not depth.PUBLIC.with_suffix(".tsv").exists()


def test_invalid_prefix_and_missing_queue_fail_closed(fixture):
    for n in (0, 4, -1, True, 2.0):
        with pytest.raises(ValueError, match="prefix"):
            depth.build(n)
    with pytest.raises(ValueError, match="frozen draw"):
        depth.build(1, write=True)
    assert not queue.queue_path(1).exists()
    with pytest.raises(ValueError, match="Choose either"):
        depth.build(write=True, verify=True)


def test_resealing_an_incorrect_baseline_does_not_bypass_total_checks(fixture, monkeypatch):
    data = depth.BASELINE.read_text().replace("light\t2\t0\t1", "light\t3\t1\t1")
    depth.BASELINE.write_text(data)
    monkeypatch.setattr(depth, "BASELINE_SHA256", queue.file_hash(depth.BASELINE))
    with pytest.raises(ValueError, match="baseline totals"):
        depth.build(1)


def test_bad_mask_or_local_accounting_cannot_pass(fixture, monkeypatch):
    queue.build(write=True)
    monkeypatch.setattr(
        depth, "_history", lambda _: depth.Mask(first={}, bodies={bytes.fromhex(capture.digest(F))})
    )
    with pytest.raises(ValueError, match="outside"):
        depth.build(write=True)
    with pytest.raises(ValueError, match="Unreconciled"):
        depth._row({}, Counter(streams=1, pages=1, received=1, duplicate_id=1, body_match=1))


def test_global_prior_ids_require_local_matches(fixture, monkeypatch):
    queue.build(write=True)
    monkeypatch.setattr(depth, "_history", lambda _: depth.Mask())
    with pytest.raises(ValueError, match="Cohort"):
        depth.build(write=True)


def test_cursor_boundary_and_normalization_belong_to_different_counts(fixture):
    stream = fixture[0]
    for n, cursor, following, rows in (
        (1, "*", "second", [raw(F, 7)] * 100),
        (2, "second", None, [raw(F, 7), raw(F.upper(), 8), raw(G, 9)]),
    ):
        payload = capture.encode({"response": {"reviews": rows, "cursor": following}})
        page = capture.normalized(stream, n, cursor, payload, capture.CUTOFF)
        path = capture.page_path(capture.ROOT, stream, n)
        if path.exists():
            path.unlink()
        capture.exclusive(path, capture.encode(page))
    queue.build(1, write=True)
    total = depth.build(1)["total"]
    assert total["pages"] == 2 and total["received"] == 103
    assert total["duplicate_id"] == 100 and total["body_match"] == 0
    assert total["added"] == 3 and total["eligible"] == 2


def test_empty_continuation_preserves_baseline(fixture):
    stream = fixture[0]
    payload = capture.encode({"response": {"reviews": []}})
    page = capture.normalized(stream, 1, "*", payload, capture.CUTOFF)
    capture.page_path(capture.ROOT, stream, 1).write_bytes(capture.encode(page))
    queue.build(1, write=True)
    total = depth.build(1)["total"]
    assert total["streams"] == total["pages"] == total["stream_games"] == 1
    assert total["received"] == total["gaining_games"] == total["eligible_games"] == 0
    assert total["previous_captured"] == total["cumulative_captured"] == 2


def test_output_links_and_changed_public_table_are_never_overwritten(fixture, tmp_path):
    queue.build(write=True)
    depth.PUBLIC.symlink_to(tmp_path / "elsewhere")
    table = depth.PUBLIC.with_suffix(".tsv")
    with pytest.raises(ValueError, match="Unsafe output path"):
        depth.build(write=True)
    assert not depth.PUBLIC.exists() and not table.exists()
    depth.PUBLIC.unlink()
    depth.build(write=True)
    table.write_text("changed")
    with pytest.raises(ValueError, match="stale"):
        depth.build(verify=True)
    with pytest.raises(ValueError, match="stale"):
        depth.build(write=True)
    assert table.read_text() == "changed"
