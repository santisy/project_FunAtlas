"""Verify inclusive timestamps, cursor handling and restart without contacting Steam."""

import json
from types import SimpleNamespace

import pytest

from scripts.studio.field import older_capture as older

STREAM = SimpleNamespace(
    ordinal=1, app=212, language="english", min_created=1700000000, page_sha256="c" * 64
)


def response(start=0, n=100, cursor="a+/="):
    reviews = [
        {
            "recommendationid": str(200 + i),
            "author": {"steamid": "76561198765432101", "hardware": "private"},
            "timestamp_created": STREAM.min_created - i,
            "timestamp_updated": STREAM.min_created + 1,
            "review": "A whole new game " + str(i),
            "language": "english",
            "voted_up": True,
        }
        for i in range(start, start + n)
    ]
    return older.encode({"response": {"reviews": reviews, "cursor": cursor}})


def test_inclusive_boundary_cursor_and_restart(tmp_path):
    seen = []

    def read(query):
        args = json.loads(query["input_json"])
        assert args["date_range_end"] == STREAM.min_created
        assert args["date_range_start"] == 1 and args["num_per_page"] == 100 and args["filter"] == 1
        seen.append(args["cursor"])
        return response() if len(seen) == 1 else response(100, 7, cursor="b")

    out = older.folder(tmp_path / "private")
    older.collect(out, [STREAM], 1, read)
    counts = older.collect(out, [STREAM], 3, read)
    assert counts["pages"] == 2 and counts["received"] == 107 and counts["valid"] == 107
    assert seen == ["*", "a+/="]
    assert older.collect(out, [STREAM], 3) == counts
    raw = older.page_path(out, STREAM, 1).read_bytes()
    for marker in (b"76561198765432101", b"author", b"recommendationid", b"hardware"):
        assert marker not in raw
    assert not (older.page_path(out, STREAM, 1).stat().st_mode & 0o077)


def test_full_loop_or_later_creation_is_not_a_valid_continuation(tmp_path):
    with pytest.raises(ValueError, match="Repeated cursor"):
        list(older.pages(tmp_path, STREAM, 3, lambda _: response(cursor="*")))
    with pytest.raises(ValueError, match="outside"):
        list(older.pages(older.folder(tmp_path / "next"), STREAM, 3, lambda _: response(start=-1)))


@pytest.mark.parametrize("tamper", ["text", "request", "app", "language", "author"])
def test_replay_rejects_changed_record_or_query(tmp_path, tamper):
    older.collect(tmp_path, [STREAM], 1, lambda _: response(n=3))
    path = older.page_path(tmp_path, STREAM, 1)
    data = older.load(path)
    if tamper == "request":
        data["origin"]["request"] = "0" * 64
    elif tamper == "app":
        data["app"] = 111
    else:
        data["records"][0][tamper] = "something else"
    path.write_bytes(older.encode(data))
    with pytest.raises(ValueError):
        older.collect(tmp_path, [STREAM], 1)


def test_nonexistent_source_is_not_an_empty_review(tmp_path):
    with pytest.raises(ValueError, match="incomplete"):
        older.collect(tmp_path, [STREAM], 1)
    with pytest.raises(ValueError, match="Unexpected pagination"):
        older.collect(tmp_path, [STREAM], 10)
    with pytest.raises(ValueError, match="paced"), older.requests(tmp_path, 0.02):
        pytest.fail("Unsafe rate accepted")
    counts = older.collect(tmp_path, [STREAM], 3, lambda _: response(n=0, cursor=None))
    assert counts["pages"] == 1 and not counts["valid"] and not counts["received"]
