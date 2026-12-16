"""Private sampler checks with invented fixtures and no recorded player material."""

import hashlib
import json
from collections import Counter
from dataclasses import replace

import pytest

from funatlas.studio.sources import Source, Span
from scripts.studio.field import coverage_draw as draw
from scripts.studio.field import passage_index as index
from scripts.studio.field.coverage_draw_rank import Choice, diverse, shingles, signal

PREFIX = "Café ☕\n"
INPUT = (
    "After I pressed the jump button too early, I missed the platform and had to restart the level."
)
PUZZLE = (
    "When I rotate the tile, the hint reveals the solution so I can no longer test my own idea."
)
RETURN = "When I had to wait for the offline reward, the timer reset my boost and I lost progress."
ZH = "如果我提前按下跳跃键，就会错过移动的平台，只能从存档点重新开始。"


def review(text, *, chinese=False, up=True, edited=False):
    return dict(
        text=text,
        sha256=index.digest(text),
        channel="review",
        language="schinese" if chinese else "english",
        created=index.UNTIL - 100,
        updated=index.UNTIL - 100 + int(edited),
        recommended=up,
        early=False,
    )


def choice(text, sample="en-up", app=1, score=50):
    chinese = sample.startswith("zh")
    hit = index._hit(app, "schinese" if chinese else "english", text, index.digest(text), 0)
    features = signal(text, chinese)
    assert features
    return Choice(hit, sample, replace(features, score=score), shingles(text, chinese))


@pytest.fixture
def mini(tmp_path):
    root, archive, table = tmp_path / "index", tmp_path / "archive", tmp_path / "frame.tsv"
    lines = ["app\tgenre\tsteam_pages\treview_inputs"]
    games, bodies = {}, {}
    for app, genre in enumerate(index.LABELS, 1):
        folder = archive / ("steam" if genre == "deckbuilder" else "casual-steam") / str(app)
        folder.mkdir(parents=True)
        (folder / "recent.json").write_text("{}")
        games[app] = draw.Game(genre, f"Fixture {app}", 0 if app == 1 else app * 3)
        rows = [review(PREFIX + f"Trial {app} " + t) for t in (INPUT, PUZZLE, RETURN)]
        # Edited, duplicated and two overlapping windows from a single source.
        rows.append(review(PREFIX + f"Trial {app} " + INPUT + " " + PUZZLE, up=False))
        rows.append(review(f"Edited trial {app} " + INPUT, edited=True))
        zh = review(PREFIX + f"第{app}次" + ZH, chinese=True, up=False)
        bodies[app] = [*rows, zh]
        for stream, batch in [("patch", []), ("en-recent", [*rows, rows[0]]), ("zh-recent", [zh])]:
            data = dict(
                app=app,
                stream=stream,
                until=index.UNTIL,
                received=len(batch),
                rejected={},
                records=batch,
                fetched=index.CUTOFF.isoformat(),
            )
            (folder / f"{stream}.json").write_text(json.dumps(data))
        lines.append(f"{app}\t{genre}\t3\t6")
    table.write_text("\n".join(lines) + "\n")
    index.build(root, archive, table)
    return root, archive, games, table, bodies


def test_end_to_end_prefixes_replay_and_reproducibility(mini, tmp_path):
    root, archive, games, table, bodies = mini
    rows, stats = draw.draw(root, archive, games, draw.History(), table)
    assert stats["indexed"] == 5 * len(games)
    assert stats["windows"] > stats["indexed"]
    assert rows[0].row["app"] == 1
    assert {item.row["genre"] for item in rows} == set(index.LABELS)
    assert len(rows) == len({r.row["source"]["sha256"] for r in rows})
    assert len(rows) == len({r.row["span"]["sha256"] for r in rows})
    assert {"en-up", "zh-down"} <= {r.row["sample"] for r in rows}
    counts = Counter()
    for i, entry in enumerate(rows, 1):
        row = entry.row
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
        assert row["rank"] == counts[app] <= 20
        assert row["priority"] == i
        source = Source.model_validate(row["source"])
        span = Span.model_validate(row["span"])
        expected = next(b for b in bodies[app] if b["sha256"] == source.sha256)
        body = expected["text"].encode()
        assert source.created == source.updated and source.resolves(body)
        assert span.start >= len(PREFIX.encode()) and span.check(body)
        assert row["passage"].encode() == body[span.start : span.end]
        hit = index._hit(app, source.language, row["passage"], source.sha256, span.start)
        assert hit.key == row["key"]
        folder = archive / ("steam" if row["genre"] == "deckbuilder" else "casual-steam")
        assert index.verify(hit, folder) == source
    assert INPUT not in repr(rows) and ZH not in json.dumps(draw.summary(rows), ensure_ascii=False)
    path = tmp_path / "private/draw.jsonl"
    digest = draw.write(rows, path)
    assert path.stat().st_mode & 0o777 == 0o600
    assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
    again, repeated = draw.draw(root, archive, games, draw.History(), table)
    assert stats == repeated and draw.write(again, path, verify=True) == digest
    with pytest.raises(ValueError, match="Selection changed"):
        draw.write(again[:-1], path)
    assert hashlib.sha256(path.read_bytes()).hexdigest() == digest


def test_full_document_exclusions_and_aliases(mini):
    root, archive, games, table, bodies = mini

    def sha(a, i):
        return bodies[a][i]["sha256"]

    prior = draw.History(
        aliases={"named-review": (1, sha(1, 3))},
        samples={1: ["named-review-fade000000", f"g1-r{sha(1, 2)[:14]}-fade000001"]},
        followup={2: [f"g2-r{sha(2, 0)[:14]}-fade000002"]},
        approved={3: {sha(3, 1)}},
        panels={4: {sha(4, 5)}},
    )
    rows, stats = draw.draw(root, archive, games, prior, table)
    assert stats["blocked"] == 5
    assert not {r.row["source"]["sha256"][:14] for r in rows} & prior.bodies
    prior.samples[1].append("g1-r0123456789abcd-fade000003")
    prior.block_keys()
    with pytest.raises(ValueError, match="absent"):
        draw.draw(root, archive, games, prior, table)


def test_panel_integrity_including_rejected_documents(tmp_path, monkeypatch):
    path = tmp_path / "pilot/accounts/d01/leads.json"
    path.parent.mkdir(parents=True)
    hit = {"app": 17, "sha256": index.digest(INPUT), "span": index.digest(PUZZLE)}
    path.write_text(json.dumps({"pool": [hit], "keep": []}))
    monkeypatch.setattr(draw, "PANELS", {"pilot": (1, 1, index._file_hash(path))})
    sources, spans = draw._panels(tmp_path)
    assert sources[17] == {hit["sha256"]} and spans == {hit["span"][:10]}
    path.write_text(json.dumps({"pool": [], "keep": []}))
    with pytest.raises(ValueError, match="changed"):
        draw._panels(tmp_path)
    path.unlink()
    with pytest.raises(ValueError, match="Missing"):
        draw._panels(tmp_path)


def test_release_gate_and_archive_drift(mini):
    root, archive, games, table, _ = mini
    with pytest.raises(ValueError, match="released game"):
        draw.draw(root, archive, {a: g for a, g in games.items() if a != 1}, draw.History(), table)
    path = archive / "steam/1/en-recent.json"
    data = json.loads(path.read_bytes())
    data["records"][0]["updated"] += 1
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="Ineligible"):
        draw.draw(root, archive, games, draw.History(), table)


def test_replay_rejects_bad_offsets_changed_vote_and_ineligible_substrings():
    item = choice(INPUT)
    source = review(INPUT)
    fetched = index.CUTOFF.isoformat()
    with pytest.raises(ValueError, match="UTF-8"):
        draw._replay(replace(item, hit=replace(item.hit, start=1)), source, fetched)
    with pytest.raises(ValueError, match="UTF-8"):
        draw._replay(item, review(INPUT, up=False), fetched)
    hit = index._hit(1, "english", INPUT[:-1], source["sha256"], 0)
    with pytest.raises(ValueError, match="eligible"):
        draw._replay(replace(item, hit=hit), source, fetched)


def test_interaction_filter_and_diverse_order():
    assert signal(INPUT, False) and signal(ZH, True)
    assert not signal(
        "I love this game because it is the best game ever and I'd highly recommend it.", False
    )
    assert not signal(
        "A bright relaxing adventure with different levels, many challenges and impressive graphics.",
        False,
    )
    assert not signal(
        "If I press jump my game crashes to desktop and I need to restart my computer.", False
    )
    a = choice(INPUT, score=69)
    duplicate = choice(INPUT + " Indeed.", score=68)
    b = choice(PUZZLE, score=52)
    c = choice(ZH, "zh-down", score=51)
    assert diverse([a, duplicate, b, c]) == [a, c, b]
    many = [
        choice(" ".join(["jump", *(f"{i}{j}x" for j in range(8)), INPUT]), score=45)
        for i in range(30)
    ]
    assert len(diverse(many)) == 20


def test_read_only_verification_and_private_mode(tmp_path):
    path = tmp_path / "private/selection.jsonl"
    with pytest.raises(ValueError, match="No frozen"):
        draw.write([], path, verify=True)
    assert not path.parent.exists()
    draw.write([], path)
    path.write_bytes(b"unexpected row\n")
    with pytest.raises(ValueError, match="changed"):
        draw.write([], path, verify=True)
    assert path.read_bytes() == b"unexpected row\n"
    path.chmod(0o644)
    with pytest.raises(ValueError, match="Insecure"):
        draw.write([], path, verify=True)
    link = path.parent / "shortcut"
    link.symlink_to(path)
    with pytest.raises(ValueError, match="symlink"):
        draw.write([], link)


def test_ambiguous_alias_or_missing_panel_source_is_fatal():
    body = index.digest(INPUT)
    prior = draw.History(samples={1: [f"g1-r{body[:14]}-fade000000"]})
    prior.block_keys()
    forged = body[:14] + "a" * 50
    with pytest.raises(ValueError, match="Ambiguous"):
        prior.check(1, {body: (), forged: ()})
    prior.panels[1] = {index.digest(PUZZLE)}
    with pytest.raises(ValueError, match="Missing approved or panel"):
        prior.check(1, {body: ()})


def test_cross_game_copies_and_historical_span_exclusions(mini):
    root, archive, games, table, bodies = mini
    # The historical body is absent from the new draw regardless of the source game.
    body = bodies[1][0]["sha256"]
    prefix = index.digest(bodies[2][1]["text"].split("\n")[1])[:10]
    prior = draw.History(aliases={"early-alias": (99, body)}, spans={prefix})
    rows, _ = draw.draw(root, archive, games, prior, table)
    assert rows
    assert all(r.row["source"]["sha256"] != body for r in rows)
    assert all(not r.row["span"]["sha256"].startswith(prefix) for r in rows)
