"""Offline fixtures for the private passage index. No recorded player text is needed."""

import json
from dataclasses import replace

import pytest

from scripts.studio.field import passage_index as p

FIRST = "The playful otters swam across the lagoon to a cluster of reeds."
SECOND = "I watched the otters return as soon as the sunlight touched the beach."
OTHER = "An otter explored the old tree just beside the river this afternoon."
ZH = (
    "小小的水獭在浅蓝色的河湾里慢悠悠地游泳回到了岸上。河岸旁边有很多青青的芦苇迎着阳光在风中摇动。"
)
PREFIX = "Café ☕\n"


def review(text, identity, *, lang="english", edited=False):
    return dict(
        text=text,
        sha256=p.digest(text),
        dedup=p.digest(str(identity)),
        channel="review",
        language=lang,
        created=p.UNTIL - 50,
        updated=p.UNTIL - 50 + int(edited),
        recommended=True,
        early=False,
    )


@pytest.fixture
def sample(tmp_path):
    archive, root, table = tmp_path / "archive", tmp_path / "private", tmp_path / "apps.tsv"
    lines = ["app\tgenre\tsteam_pages\treview_inputs"]
    for app, genre in enumerate([*p.LABELS, "puzzle"], 1):
        folder = archive / ("steam" if genre == "deckbuilder" else "casual-steam") / str(app)
        folder.mkdir(parents=True)
        (folder / "recent.json").write_text("{}")
        body = PREFIX + FIRST + " " + SECOND
        en = [
            review(body, 1),
            review(body, 2),  # Duplicate body.
            review(OTHER + " discarded", 1),  # Duplicate identity.
            review(OTHER, 3),
            review(OTHER + " Edited.", 4, edited=True),
            review(OTHER[:-1] + " https://example.com", 5),
        ]
        zh = [
            review(PREFIX + ZH, 6, lang="schinese"),
            review(ZH, 7, lang="schinese", edited=True),
        ]
        for stream, rows in [("patch", []), ("en-recent", en), ("zh-recent", zh)]:
            page = dict(
                app=app,
                stream=stream,
                until=p.UNTIL,
                received=len(rows),
                rejected={},
                records=rows,
                fetched=p.CUTOFF.isoformat(),
            )
            (folder / f"{stream}.json").write_text(json.dumps(page))
        lines.append(f"{app}\t{genre}\t3\t6")
    table.write_text("\n".join(lines) + "\n")
    p.build(root, archive, table)
    return root, archive, table


def test_all_windows_replay_and_reproducible_build(sample):
    root, archive, table = sample
    manifest = p.audit(root, archive, table)
    assert manifest == p.build(root.parent / "replica", archive, table)
    assert root.stat().st_mode & 0o777 == 0o700
    assert all(f.stat().st_mode & 0o777 == 0o600 for f in root.iterdir())
    assert set(manifest["genres"]) == set(p.LABELS)
    group = manifest["genres"]["deckbuilder"]
    assert group["english"] == dict(reviews=4, unchanged=3, documents=2, passages=4)
    assert group["schinese"] == dict(reviews=2, unchanged=1, documents=1, passages=3)
    assert group["bytes"] == (root / "deckbuilder.sqlite").stat().st_size
    assert FIRST not in json.dumps(manifest)
    with pytest.raises(FileExistsError):
        p.build(root, archive, table)


def test_bm25_distinct_reviews_porter_and_app_scope(sample):
    root, _, _ = sample
    hits = p.search(root, "puzzle", ["Otters"])
    assert len(hits) == len({(h.app, h.sha256) for h in hits}) == 4
    assert {h.app for h in hits} == {2, 7}
    assert p.search(root, "puzzle", ["otter", "otter"], limit=2) == hits[:2]
    assert p.search(root, "puzzle", ["otter"], app=7) == [h for h in hits if h.app == 7]
    assert p.search(root, "puzzle", ["otter"], app=1) == []
    assert p.search(root, "puzzle", ["otter"], limit=0) == []
    assert p.search(root, "puzzle", ["game", "AND", "", '":*']) == []
    assert p.search(root, "puzzle", ["discarded", "example.com", "edited"]) == []
    assert p.search(root, "puzzle", ['"lagoon" *: (NOT -river)']) == p.search(
        root, "puzzle", ["lagoon river"]
    )
    assert [h.app for h in p.search(root, "puzzle", ["lagoon"])] == [2, 7]


@pytest.mark.parametrize(
    ("genre", "app", "capture", "language", "term"),
    [
        ("deckbuilder", 1, "steam", "english", "lagoon"),
        ("puzzle", 2, "casual-steam", "schinese", "浅蓝色"),
    ],
)
def test_utf8_spans_and_source_keys(sample, genre, app, capture, language, term):
    root, archive, _ = sample
    (hit,) = p.search(root, genre, [term], app=app, language=language)
    assert hit.start == len(PREFIX.encode())
    assert hit.end - hit.start == len(hit.text.encode())
    assert hit.span == p.digest(hit.text) and hit.text not in repr(hit)
    source = p.verify(hit, archive / capture)
    assert source.key == f"g{app}-r{hit.sha256[:14]}"
    assert hit.key == f"{source.key}-{hit.span[:10]}"
    assert source.language == hit.language == language
    assert source.created == source.updated == p.UNTIL - 50
    assert source.fetched == p.CUTOFF and source.sha256 == hit.sha256


def test_bigrams_respect_boundaries_and_language(sample):
    root, _, _ = sample
    assert list(p._bigrams("浅蓝色，河湾！")) == ["浅蓝", "蓝色", "河湾"]
    assert p.search(root, "puzzle", ["蓝", "色"], language="schinese") == []
    assert p.search(root, "puzzle", ["色河"], language="schinese") == []
    assert p.search(root, "puzzle", ["otters"], language="schinese") == []
    assert p.search(root, "puzzle", ["浅蓝色"]) == []
    found = p.search(root, "puzzle", ['*("蓝色" + "河湾")'], language="schinese")
    assert [h.app for h in found] == [2, 7]


def test_invalid_hits_and_unscreened_substrings_fail(sample):
    root, archive, _ = sample
    (hit,) = p.search(root, "deckbuilder", ["lagoon"])
    for changes in (
        {"language": "schinese"},
        {"text": hit.text[:-1]},
        {"key": "wrong"},
        {"sha256": "0" * 64},
        {"start": hit.start + 1},
        {"end": hit.end + 1},
        {"span": "0" * 64},
        {"app": True},
    ):
        with pytest.raises(ValueError):
            p.verify(replace(hit, **changes), archive / "steam")
    partial = p._hit(hit.app, hit.language, hit.text[:-1], hit.sha256, hit.start)
    with pytest.raises(ValueError, match="eligible"):
        p.verify(partial, archive / "steam")


def test_tampered_archive_and_index_are_rejected(sample):
    root, archive, table = sample
    (hit,) = p.search(root, "deckbuilder", ["lagoon"])
    page = archive / "steam/1/en-recent.json"
    data = json.loads(page.read_bytes())
    data["records"][0]["updated"] += 1
    page.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="archived"):
        p.verify(hit, archive / "steam")
    with pytest.raises(ValueError):
        p.audit(root, archive, table)
    data["until"] += 1
    page.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="metadata"):
        p.verify(hit, archive / "steam")
    path = root / "deckbuilder.sqlite"
    raw = path.read_bytes()
    path.write_bytes(b"!" + raw[1:])
    with pytest.raises(ValueError, match="hash"):
        p.search(root, "deckbuilder", ["lagoon"])


def test_scope_is_validated_before_access(tmp_path):
    for kwargs in ({"language": "english WHERE 1"}, {"app": 0}, {"limit": -1}):
        with pytest.raises(ValueError):
            p.search(tmp_path, "puzzle", ["lagoon"], **kwargs)
    with pytest.raises(ValueError):
        p.search(tmp_path, "../other", ["lagoon"])


def test_query_limit_does_not_limit_indexing(sample):
    root, archive, table = sample
    page = archive / "steam/1/en-recent.json"
    data = json.loads(page.read_bytes())
    data["records"].extend(review(f"Survey {i} {OTHER}", i) for i in range(10, 50))
    data["received"] += 40
    page.write_text(json.dumps(data))
    target = root.parent / "more"
    with pytest.raises(ValueError, match="totals"):
        p.build(root.parent / "wrong", archive, table)
    table.write_text(table.read_text().replace("deckbuilder\t3\t6", "deckbuilder\t3\t46"))
    p.build(target, archive, table)
    assert len(p.search(target, "deckbuilder", ["otter"])) == 20
    hits = p.search(target, "deckbuilder", ["otter"], limit=100, app=1)
    assert len(hits) == len({hit.sha256 for hit in hits}) == 42


def test_dates_language_and_body_hash_are_verified(sample):
    root, archive, _ = sample
    (hit,) = p.search(root, "deckbuilder", ["lagoon"])
    page = archive / "steam/1/en-recent.json"
    original = page.read_bytes()
    for changes in [
        dict(created=p.UNTIL + 1, updated=p.UNTIL + 1),
        dict(language="schinese"),
        dict(text=OTHER),
    ]:
        data = json.loads(original)
        data["records"][0].update(changes)
        page.write_text(json.dumps(data))
        with pytest.raises(ValueError, match="Invalid review"):
            p.verify(hit, archive / "steam")
