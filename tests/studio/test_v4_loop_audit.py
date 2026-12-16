"""A catalog loop diagnostic must abstain safely and leave the retrieval sample alone."""

import json
from hashlib import sha256
from types import SimpleNamespace

import pytest

from funatlas.studio.genres import LABELS
from funatlas.studio.sources import Span
from scripts.studio.casual_catalog_api import encode
from scripts.studio.field.capture import digest
from scripts.studio.field.loop_audit import counts, coverage
from scripts.studio.field.loop_check import classify, criteria, prompt
from scripts.studio.field.loop_sources import blind, mask, read_sources, sample


def test_classification_binds_two_exact_utf8_spans_and_removes_contacts():
    source = "Café Shift. Orders cost 3. Write team@studio.test or call 12345678901."
    status, spans = classify(source, '{"decision":"clear","phrases":["Café","Orders cost 3"]}')
    assert status == "clear"
    assert all(Span.model_validate(row).check(source.encode()) for row in spans)
    assert spans[1]["start"] == source.encode().index(b"Orders")
    assert len(source) == len(mask(source))
    assert set(criteria()) == LABELS.keys()
    body = prompt(criteria()["management"], source)
    assert body["messages"][1]["content"] == mask(source)
    for value in ("team@", "12345678901"):
        assert value not in str(body)
        decision, _ = classify(source, json.dumps(dict(decision="partial", phrases=[value])))
        assert decision == "unmatched"


@pytest.mark.parametrize(
    ("reply", "verdict"),
    [
        ('{"decision":"partial","phrases":["run"]}', "partial"),
        ('{"decision":"unclear","phrases":[]}', "unclear"),
        ('{"decision":"unclear","phrases":["run"]}', "invalid"),
        ('{"decision":"clear","phrases":["run","run"]}', "invalid"),
        ('{"decision":"clear","phrases":["run","draw"]}', "unmatched"),
        ('{"decision":"partial","phrases":["run"],"other":"text"}', "invalid"),
        ('{"decision":"unclear","decision":"clear","phrases":[]}', "invalid"),
        ("null", "invalid"),
    ],
)
def test_no_fabricated_support(reply, verdict):
    assert classify("A run.", reply)[0] == verdict


def test_frozen_sampling_does_not_leak_the_depth_stratum():
    groups = {i: "deckbuilder" for i in range(100)}
    groups.update({i: "puzzle" for i in range(100, 200)})
    pack = SimpleNamespace(genres=groups, sampled=set(range(100, 161)))
    keys = sample(pack)
    assert len(set(keys)) == len(keys) == 80
    assert len(set(keys) & pack.sampled) == 10
    assert sum(k < 100 for k in keys) == 60
    original = blind(pack, {})
    pack.genres = dict(reversed(list(pack.genres.items())))
    assert blind(pack, {}) == original
    assert set(json.loads(original.splitlines()[0])) == {"app", "group", "text"}
    m = counts(
        ["clear", "partial", "unclear", "unavailable"], ["clear", "unclear", "invalid", "changed"]
    )
    assert (m["selected"], m["assessable"], m["binary_agreement"], m["exact"]) == (4, 3, 3, 1)


def test_changed_listing_not_substituted_even_if_the_title_matches(tmp_path):
    pack = SimpleNamespace(
        catalog={k: SimpleNamespace(sha256=digest("run"), nbytes=3) for k in range(1, 4)},
        genres=dict.fromkeys(range(1, 4), "deckbuilder"),
    )
    batch = {
        "key": "page",
        "rows": [
            {"id": 1, "appid": 1, "full_description_bbcode": "run"},
            {"id": 2, "appid": 2, "full_description_bbcode": "ran"},
            {"id": 3, "appid": 1, "full_description_bbcode": "run"},
        ],
    }
    page = tmp_path / "page.json"
    page.write_bytes(encode({**batch, "checksum": sha256(encode(batch)).hexdigest()}))
    assert read_sources(pack, [tmp_path]) == ({1: "run"}, {2: "changed", 3: "missing"})
    page.write_bytes(page.read_bytes().replace(b"run", b"ran"))
    with pytest.raises(ValueError, match="snapshot"):
        read_sources(pack, [tmp_path])
    row = dict(
        app=1, genre="deckbuilder", source=digest("run"), decision="clear", spans=[], receipt="x"
    )
    (tmp_path / "loops.jsonl").write_bytes(encode(row))
    with pytest.raises(ValueError, match="description"):
        coverage(pack, tmp_path)


def test_matching_description_outranks_a_shorter_summary_in_either_order(tmp_path):
    text = "a" * 9001
    catalog = {1: SimpleNamespace(sha256=digest(text), nbytes=len(text))}
    pack = SimpleNamespace(catalog=catalog)
    for i, body in enumerate(["summary", text]):
        batch = {"key": str(i), "rows": [{"id": 1, "appid": 1, "full_description_bbcode": body}]}
        path = tmp_path / str(i)
        path.mkdir()
        data = encode({**batch, "checksum": sha256(encode(batch)).hexdigest()})
        (path / f"{i}.json").write_bytes(data)
    pages = [tmp_path / "0", tmp_path / "1"]
    assert read_sources(pack, pages) == ({}, {1: "oversize"})
    assert read_sources(pack, pages[::-1]) == ({}, {1: "oversize"})
