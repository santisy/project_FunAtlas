"""Invented fixtures for the offline, vocabulary-independent second draw."""

import json
from collections import Counter
from hashlib import sha256

import pytest

from funatlas.studio.sources import Source, Span
from scripts.studio.field import coverage_draw as draw
from scripts.studio.field import coverage_extension as ext
from scripts.studio.field import passage_index as ix
from scripts.studio.field.selection import clean_key

BASE = "The blue wooden lighthouse stands on a narrow strip of sandy coastline."
NEXT = BASE.replace("blue", "gold")
PREFIX = "Café ☕\n"


def review(body, *, edited=False, up=True):
    return dict(
        text=body,
        sha256=ix.digest(body),
        channel="review",
        language="english",
        recommended=up,
        early=False,
        created=ix.UNTIL - 100,
        updated=ix.UNTIL - 100 + int(edited),
    )


def windows(row):
    body = row["text"]
    return [
        (len(body[:i].encode()), value) for i, value in ix.windows(body, chinese=False, patch=False)
    ]


def test_longest_safe_by_characters_then_byte_start():
    mask = ext.Mask(draw.History())
    long = BASE[:-1] + " " + NEXT[:-1]
    # Longer candidates with unsafe or sensitive content must never win.
    body = PREFIX + long + " #coast\n" + long + " discord\n" + BASE + "\n" + NEXT
    row = review(body)
    choice = ext.longest(1, row, reversed(windows(row)), mask, Counter())
    assert choice.hit.text == BASE
    assert choice.hit.start == len(body[: body.index("\n" + BASE + "\n") + 1].encode())
    draw._replay(choice, row, ix.CUTOFF.isoformat())
    wider = NEXT.replace("coastline", "côastlïne")
    row = review(wider + "\n" + BASE[:-1] + "s.")
    assert len(wider.encode()) > len((BASE[:-1] + "s.").encode())
    picked = ext.longest(3, row, windows(row), ext.Mask(draw.History()), Counter())
    assert picked.hit.text == BASE[:-1] + "s."


def test_exclude_whole_documents_and_try_next_unique_span():
    mask = ext.Mask(draw.History())
    row = review(BASE + " " + NEXT)
    mask.reserve(ix.digest("prior review"), row["sha256"])
    stats = Counter()
    assert ext.longest(1, row, windows(row), mask, stats) is None
    assert stats["known_digest"] == 1
    other = review(PREFIX + BASE.upper() + "\n" + NEXT)
    mask.normalized.add(ext._norm(BASE))
    chosen = ext.longest(2, other, windows(other), mask, stats)
    assert chosen.hit.text == NEXT
    copy = review(NEXT.upper().rstrip(".") + "!")
    assert ext.longest(3, copy, windows(copy), mask, stats) is None
    assert stats["known_normalized_body"] == 1
    unsafe = review(BASE[:-1] + " #support.")
    assert ext.longest(4, unsafe, windows(unsafe), mask, stats) is None
    assert stats["no_safe_passage"] == 1


def test_mapping_reads_only_digest_pairs_and_rejects_drift(tmp_path, monkeypatch):
    path = tmp_path / "mapping.jsonl"
    pairs = [(ix.digest(str(i)), ix.digest("span" + str(i))) for i in range(720)]
    digest = sha256("".join(h + w for h, w in pairs).encode()).hexdigest()
    monkeypatch.setattr(ext, "STUDY_SHA", digest)

    def write(field):
        path.write_text(
            "".join(json.dumps(dict(source=h, span=w, unrelated=field)) + "\n" for h, w in pairs)
        )
        path.chmod(0o600)

    write("ignored")
    assert ext._study(path) == set(pairs)
    write("changed")
    assert ext._study(path) == set(pairs)
    pairs.reverse()
    write("changed")
    with pytest.raises(ValueError, match="locators changed"):
        ext._study(path)
    path.chmod(0o644)
    with pytest.raises(ValueError, match="private"):
        ext._study(path)


@pytest.fixture
def sample(tmp_path):
    root, archive, table = tmp_path / "index", tmp_path / "capture", tmp_path / "apps.tsv"
    lines = ["app\tgenre\tsteam_pages\treview_inputs"]
    games = {}
    bodies = {}
    for app, genre in enumerate(ix.LABELS, 1):
        folder = archive / ("steam" if genre == "deckbuilder" else "casual-steam") / str(app)
        folder.mkdir(parents=True)
        (folder / "recent.json").write_text("{}")
        games[app] = draw.Game(genre, f"Example {app}", 0 if app == 1 else app)
        entries = [
            review(PREFIX + f"Place {app} {i} " + BASE + " " + NEXT, up=i % 2 == 0)
            for i in range(25 if app == 1 else 3)
        ]
        entries.extend([review(BASE[:-1] + " #support."), review(BASE + " revised", edited=True)])
        # A normalized copy in an earlier cohort must lose to a historical window in a later one.
        if app == 1:
            entries.append(review(BASE.upper()))
        if app == 6:
            entries.append(review(PREFIX + BASE))
        bodies[app] = entries
        for stream, rows in [("en-recent", entries), ("zh-recent", []), ("patch", [])]:
            page = dict(
                app=app,
                stream=stream,
                until=ix.UNTIL,
                received=len(rows),
                rejected={},
                records=rows,
                fetched=ix.CUTOFF.isoformat(),
            )
            (folder / f"{stream}.json").write_text(json.dumps(page))
        lines.append(f"{app}\t{genre}\t3\t{len(entries)}")
    table.write_text("\n".join(lines) + "\n")
    ix.build(root, archive, table)
    return root, archive, games, table, bodies


def test_uncapped_draw_verified_reproducible_and_novel(sample, tmp_path):
    root, archive, games, table, bodies = sample
    old = bodies[2][0]["sha256"]
    prior = draw.History(samples={2: [f"g2-r{old[:14]}-fade000000"]})
    reserved = bodies[6][-1]["sha256"]
    mask = ext.Mask(prior, recent={(reserved, ix.digest(BASE))})
    result, stats = ext.extend(root, archive, games, mask, table)
    assert stats["known_normalized_body"] >= 1
    assert len(result) == 39 and result[0].row["app"] == 1
    assert len({clean_key(i.row["passage"]) for i in result}) == len(result)
    assert not {old, reserved} & {i.row["source"]["sha256"] for i in result}
    assert not mask.normalized and not prior.bodies
    counts = Counter()
    for i, item in enumerate(result, 1):
        row = item.row
        assert set(row) == {
            "key",
            "genre",
            "app",
            "title",
            "source",
            "span",
            "sample",
            "passage",
            "rank",
            "priority",
            "score",
        }
        app = row["app"]
        counts[app] += 1
        assert row["priority"] == i and row["rank"] == counts[app] and row["score"] == 0
        source, span = Source.model_validate(row["source"]), Span.model_validate(row["span"])
        hit = ix._hit(app, source.language, row["passage"], source.sha256, span.start)
        folder = archive / ("steam" if row["genre"] == "deckbuilder" else "casual-steam")
        assert ix.verify(hit, folder) == source and hit.key == row["key"]
        assert row["passage"].endswith(BASE + " " + NEXT)
    assert counts[1] == 25
    path = tmp_path / "private/extension.jsonl"
    digest = draw.write(result, path)
    again, stats2 = ext.extend(root, archive, games, mask, table)
    assert stats == stats2 and draw.write(again, path, verify=True) == digest
    assert path.stat().st_mode & 0o777 == 0o600
    assert BASE not in repr(result) and BASE not in json.dumps(ext.summary(result, set()))


def test_reject_missing_prior_span_wrong_game_and_changed_archive(sample):
    root, archive, games, table, bodies = sample
    recent = {(bodies[1][0]["sha256"], ix.digest("absent"))}
    with pytest.raises(ValueError, match="Prior"):
        ext.extend(root, archive, games, ext.Mask(draw.History(), recent), table)
    del games[6]
    with pytest.raises(ValueError, match="Released"):
        ext.extend(root, archive, games, ext.Mask(draw.History()), table)
    games[6] = draw.Game("tabletop", "Restored", 6)
    path = archive / "steam/1/en-recent.json"
    data = json.loads(path.read_bytes())
    data["records"][0]["updated"] += 1
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="Archive hash changed"):
        ext.extend(root, archive, games, ext.Mask(draw.History()), table)


def test_previous_draw_digest_and_unique_inputs(tmp_path, monkeypatch):
    path = tmp_path / "coverage.jsonl"
    h, span = ix.digest(PREFIX + BASE), ix.digest(BASE)
    row = {"app": 7, "source": {"sha256": h}, "span": {"sha256": span}}
    path.write_text(json.dumps(row) + "\n")
    path.chmod(0o600)
    monkeypatch.setattr(ext, "COVERAGE_SHA", ix._file_hash(path))
    monkeypatch.setattr(ext, "_study", lambda _: {(h, span)})
    mask = ext.inputs(path, tmp_path / "unused", draw.History())
    assert mask.recent == {(h, span)} and mask.coverage_games == {7}
    current = mask.working_copy()
    assert current.blocked(h) and current.blocked(span)
    path.write_text("{}\n")
    with pytest.raises(ValueError, match="Previous private draw changed"):
        ext.inputs(path, tmp_path / "unused", draw.History())
