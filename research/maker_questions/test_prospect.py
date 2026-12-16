"""Use synthetic reviews. No private captures or study judgments are needed."""

import json
import sqlite3
import sys
from contextlib import closing, nullcontext

import pytest

from research.maker_questions import prospect as p


def review(text, *, language="english", updated=1):
    return dict(text=text, sha256=p.digest(text), language=language, created=1, updated=updated)


LAKE = "I visited the lagoon again to enjoy the sound of the water."
SEA = "My boat can cross into the ocean whenever I unlock the gate."


def test_all_safe_windows_with_original_byte_ranges(monkeypatch):
    body = "Café ☕\n" + LAKE + " " + SEA
    rows = [
        review(body),
        review(LAKE, updated=2),
        review(SEA, language="schinese"),
        review(LAKE[:-1] + " https://example.com"),
    ]
    monkeypatch.setattr(p, "review_rows", lambda capture, app: iter(rows))
    with closing(sqlite3.connect(":memory:")) as db:
        stats = p.build(db, None, {1: 4})
        assert stats == dict(games=1, reviews=4, unchanged_english=2, documents=1, passages=3)
        records = db.execute("SELECT * FROM passages ORDER BY rowid").fetchall()
        assert [r[0] for r in records] == [LAKE, LAKE + " " + SEA, SEA]
        for text, app, sha, start in records:
            assert app == 1 and sha.hex() == p.digest(body)
            assert body.encode()[start : start + len(text.encode())] == text.encode()


def test_distinct_documents_ties_and_masking(monkeypatch):
    rows = {4: SEA, 3: LAKE, 2: LAKE, 1: LAKE + "\n" + LAKE + "\n" + LAKE}
    monkeypatch.setattr(p, "review_rows", lambda capture, app: [review(rows[app])])
    with closing(sqlite3.connect(":memory:")) as db:
        p.build(db, None, dict.fromkeys(rows, 1))
        item = dict(id="test", question="Lagoons?", criterion="Unused word")
        masked, source = p.panel(db, 5, item, ["ocean"])
        assert source["exploratory"]
        assert [h["app"] for h in source["question"]] == [1, 2, 3]
        assert [h["app"] for h in source["expanded"]] == [4, 1, 2]
        assert [h["rank"] for h in source["expanded"]] == [1, 2, 3]
        assert LAKE not in json.dumps(source) and SEA not in json.dumps(source)
        assert set(masked) == {"question", "criterion", "panel", "records"}
        assert all(set(r) == {"slot", "text"} for r in masked["records"])
        texts = {r["slot"]: r["text"] for r in masked["records"]}
        assert sorted(texts) == [1, 2] and set(texts.values()) == {LAKE, SEA}
        for h in source["question"] + source["expanded"]:
            assert p.digest(texts[h["slot"]]) == h["span"]
        _, again = p.panel(db, 5, dict(item, criterion="ocean"), ["ocean"])
        assert source == again
        assert not p.panel(db, 6, item, ["ocean"])[1]["exploratory"]
        assert list(p.retrieve(db, p.query("the game?"))) == []


def test_only_saved_update_searches_can_expand(tmp_path):
    item = dict(id="test", genre="example", question='Lagoons "AND" lagoons?')
    turn = dict(id=item["id"], request=item, arm="update", response=dict(searches=["OCEAN"]))
    path = tmp_path / "turns.jsonl"
    path.write_text(json.dumps(dict(arm="base")) + "\n" + json.dumps(turn))
    searches = p.phrases(path, [item])["test"]
    assert p.query(item["question"]) == '"lagoons"'
    assert p.query(item["question"], searches) == '"lagoons" OR "ocean"'
    with pytest.raises(ValueError, match="Request changed"):
        p.phrases(path, [dict(item, genre="other")])


def test_mismatched_capture_fails(monkeypatch):
    monkeypatch.setattr(p, "review_rows", lambda capture, app: [review(LAKE)])
    with closing(sqlite3.connect(":memory:")) as db, pytest.raises(ValueError, match="count"):
        p.build(db, None, {1: 2})


def test_saved_reading_and_source_ranges():
    from . import prospect_score as result

    report = result.score()
    assert report == result.read(result.OUTPUT)
    assert report["readings"] == 102
    assert report["documents"] == 190800 and report["windows"] == 1228768
    assert report["other"]["n"] == 15 and report["exploratory"]["n"] == 5
    raw = report["all"]["question"]["direct"]
    expanded = report["all"]["expanded"]["direct"]
    assert (len(raw), len(expanded), len(set(raw + expanded))) == (2, 3, 4)
    locations = result.read(result.OFFSETS)
    assert len(locations) == 6 and len({r["previous"] for r in locations}) == 5
    assert [(r["id"], r["key"]) for r in locations] == [
        (r["id"], r["key"]) for r in report["direct_windows"]
    ]
    for r in locations:
        assert r["key"].rsplit("-", 1)[0] == r["previous"].rsplit("-", 1)[0]
        assert r["old_span"].startswith(r["previous"].split("-")[-1])
        assert not r["overlap"]
        assert max(r["old_start"], r["new_start"]) >= min(r["old_end"], r["new_end"])


@pytest.mark.parametrize("change", ["repeated", "private", "wrong_scope"])
def test_mask_rejects_bad_documents(change):
    from . import prospect_score as result

    data = result.read(result.MAPPING)
    rows = data["panels"][0]["question"]
    if change == "repeated":
        rows[1] = dict(rows[0], rank=2)
    elif change == "private":
        rows[0]["text"] = "No original text belongs in the mapping."
    else:
        rows[0]["app"] = data["panels"][-1]["expanded"][0]["app"]
    with pytest.raises(ValueError):
        result.validate(data)


def test_new_question_does_not_load_study(monkeypatch, capsys):
    writes = {}
    monkeypatch.setattr(p, "questions", lambda: pytest.fail("Unexpected study access"))
    monkeypatch.setattr(p, "phrases", lambda *_: pytest.fail("Unexpected study access"))
    monkeypatch.setattr(p, "review_rows", lambda capture, app: [review(SEA)])
    monkeypatch.setattr(p, "save_or_verify", writes.__setitem__)
    monkeypatch.setattr(p.os, "umask", lambda _: None)
    monkeypatch.setattr(
        sys, "argv", ["prospect", "search", "puzzle", "lagoon", "--phrase", "ocean"]
    )
    with closing(sqlite3.connect(":memory:")) as db:
        p.build(db, None, {1: 1})
        monkeypatch.setattr(p, "opened", lambda genre: nullcontext((db, {})))
        p.main()
    ((target, data),) = writes.items()
    assert target.parent == p.PRIVATE
    assert json.loads(data)[0]["text"] == SEA
    assert SEA not in capsys.readouterr().out
