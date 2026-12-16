"""Verify the public selector and invented page metadata without Steam or the archive."""

import json
from collections import Counter
from hashlib import sha256

import pytest

from scripts.studio.field import pagination_frame as selector


@pytest.fixture(scope="module")
def rows():
    return selector.frame()


def test_every_full_recent_stream_and_only_full_recent_streams(rows):
    expected = {}
    for item in selector.report.lines(selector.PLANS):
        if item["stage"] not in ("steam", "casual"):
            continue
        for prefix, lang in selector.index.LANGUAGES.items():
            page = item["channels"][f"{prefix}-recent"]
            if page["received"] == 100:
                expected[item["app"], lang] = page
    games = {g["app"]: g for g in selector.report.read_tsv(selector.LEDGER)}
    assert len(games) == 7300 and len(expected) == len(rows) == 2650
    for i, r in enumerate(rows, 1):
        page = expected.pop((r.app, r.language))
        game = games[r.app]
        assert (r.genre, r.plan, r.depth) == (game["genre"], game["plan"], game["retained_docs"])
        assert r.captured_docs == game["captured_docs"]
        assert r.usable_docs == game["usable_docs"]
        assert r.supply == r.usable_docs - game["sampled_usable_docs"] - game["legacy_usable_docs"]
        assert r.ordinal == i and r.recent_kept == 100 - sum(page["rejected"].values())
        assert r.recent_docs == page["distinct"] <= r.recent_kept
        assert r.recent_docs <= r.language_docs <= r.captured_docs
        assert 0 < r.min_created <= selector.index.UNTIL
        assert 1 <= r.oldest_ties <= r.recent_kept
        assert len(bytes.fromhex(r.page_sha256)) == 32
    assert not expected


def test_breadth_first_then_other_language_with_reproducible_priorities(rows):
    assert rows == selector._rank(rows[::-1])
    assert Counter(r.language for r in rows) == {"english": 1897, "schinese": 753}
    first = {r.app: r for r in rows[:2042]}
    assert len(first) == 2042
    assert len({r.app for r in rows[2042:]}) == 608
    assert {r.genre for r in rows[:6]} == selector.index.LABELS.keys()
    assert Counter(r.depth for r in rows[:1016]) == {0: 490, 1: 526}
    assert all(r.depth > 1 for r in rows[1016:2042])
    for r in rows[2042:]:
        other = first[r.app]
        assert other.language != r.language and other.language_docs <= r.language_docs
        assert other.language_docs + r.language_docs == r.captured_docs
    for batch in (rows[:2042], rows[2042:]):
        assert [r.depth for r in batch[6:]] == sorted(r.depth for r in batch[6:])
        for genre in selector.index.LABELS:
            pairs = [(r.depth, r.supply) for r in batch if r.genre == genre]
            assert pairs == sorted(pairs)


def test_counts_do_not_double_count_games_or_promise_new_documents(rows):
    outputs = selector.artifacts(rows)
    for name, data in outputs.items():
        assert (selector.DEST / name).read_bytes() == data
        assert str(selector.report.ROOT).encode() not in data
    summary = json.loads(outputs["pagination-frame.json"])
    total = summary["total"]
    assert total["all_games"] == dict(
        captured_docs=545678, usable_docs=334091, supply=244354, retained_docs=13848
    )
    assert total["eligible_games"] == dict(
        captured_docs=400148, usable_docs=241568, supply=179791, retained_docs=9236
    )
    assert total["full_games"] + total["both_languages"] == total["full_streams"]
    assert summary["capture"]["recent_pages"] == 14600
    assert summary["capture"]["full_kept"] == 264369
    assert summary["capture"]["full_distinct"] == 261594
    assert summary["capture"]["full_with_votes"] == 849
    assert summary["capture"]["vote_docs_in_full_streams"] == 97805
    assert summary["capture"]["full_with_oldest_ties"] == 1
    for key in ("by_plan", "by_genre", "by_supply", "by_capture", "by_parent_depth"):
        for count in ("games", "full_games", "full_streams", "english", "schinese"):
            assert sum(item[count] for item in summary[key].values()) == total[count]
    for n, bounds in summary["further_rows"].items():
        assert bounds == dict(minimum=0, maximum=int(n) * 265000)


def test_uses_all_stored_creation_times_before_dedup_and_ignores_vote_pages():
    metadata = dict(received=100, fetched=selector.index.CUTOFF.isoformat(), rejected={"bad": 97})
    page = dict(
        app=42,
        stream="en-recent",
        until=selector.index.UNTIL,
        records=[
            dict(channel="review", language="english", created=t, updated=10) for t in (1, 1, 7)
        ],
        **metadata,
    )

    def hint(**kwargs):
        raw = json.dumps({**page, **kwargs}).encode()
        return selector._hint(raw, 42, "english", metadata)

    assert hint() == (1, 2, sha256(json.dumps(page).encode()).hexdigest())
    for change in (
        {"app": 41},
        {"stream": "en-up"},
        {"stream": "zh-recent"},
        {"received": 99},
        {"until": selector.index.UNTIL - 1},
        {"records": []},
        {"rejected": {"bad": 98}},
    ):
        with pytest.raises(ValueError, match="mismatched"):
            hint(**change)
    for value in (0, True, 1.5, 11):
        page["records"][0]["created"] = value
        with pytest.raises(ValueError, match="metadata"):
            hint()


def test_capture_paths_only_resolve_known_apps(rows, tmp_path):
    for r in rows:
        sub = "steam" if r.genre == "deckbuilder" else "casual-steam"
        page = "en-recent.json" if r.language == "english" else "zh-recent.json"
        assert selector.archive_path(r.app, tmp_path) == tmp_path / sub / str(r.app)
        assert r.recent_path(tmp_path) == tmp_path / sub / str(r.app) / page
    for bad in (True, 0, -1, "../other", 2**32, 2**32 - 1):
        with pytest.raises(ValueError):
            selector.archive_path(bad, tmp_path)
    assert not list(tmp_path.iterdir())


def test_altering_timestamps_and_updating_companion_hash_cannot_change_queue(tmp_path, rows):
    data = selector._tsv(rows).replace(str(rows[0].min_created).encode(), b"100", 1)
    summary = json.loads((selector.DEST / "pagination-frame.json").read_bytes())
    summary["tsv_sha256"] = sha256(data).hexdigest()
    (tmp_path / "pagination-frame.json").write_text(json.dumps(summary))
    (tmp_path / "pagination-frame.tsv").write_bytes(data)
    with pytest.raises(ValueError, match="provenance"):
        selector.frame(tmp_path)
