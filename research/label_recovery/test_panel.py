"""Synthetic tests for exclusion, deterministic sampling, byte binding and masking."""

import json
from dataclasses import replace
from types import SimpleNamespace as Box

import pytest

from funatlas.studio.sources import Span

from . import panel as p
from .population import ceilings, linkage_check, population_audit


def item(index, *, app=1, outcome=p.CASE, sample="en-up", excluded=(), plan="light"):
    doc = p.digest(f"document-{index}".encode())[:14]
    span = p.digest(f"piece-{index}".encode())[:10]
    key = f"g{app}-r{doc}-{span}"
    return p.Item(
        app,
        "puzzle",
        plan,
        key,
        "casual",
        sample,
        outcome,
        "topic",
        p.exposures(key, Box(sources={})),
        excluded,
    )


def test_matches_are_independent_of_record_order_and_ignore_previously_exposed_rows():
    case = item(1)
    eligible = item(2, outcome=p.CONTROL)
    rows = [
        case,
        eligible,
        item(3, outcome=p.CONTROL, app=2),
        item(4, outcome=p.CONTROL, sample="en-down"),
        item(5, outcome=p.CONTROL, excluded=("test",)),
        item(6, outcome=p.CONTROL, sample="zh-up"),
        item(7, app=3, excluded=("historical",)),
        item(8, app=4, plan="depth"),
        item(9, outcome=p.CONTROL, app=4, plan="depth"),
    ]
    assert p.draw(rows, ["puzzle"], 1) == [(case, eligible)]
    assert p.draw(reversed(rows), ["puzzle"], 1) == [(case, eligible)]


def test_languages_never_cross_and_each_pair_has_its_own_game():
    cases = [item(1), item(2, app=2)]
    controls = [item(3, app=2, outcome=p.CONTROL), item(4, app=3, outcome=p.CONTROL)]
    pairs = p.draw(cases + controls, ["puzzle"], 2)
    assert {(a.app, b.app) for a, b in pairs} == {(1, 3), (2, 2)}
    with pytest.raises(ValueError, match="No matched control"):
        p.draw([cases[0], replace(controls[0], sample="zh-up")], ["puzzle"], 1)
    with pytest.raises(ValueError, match="Insufficient distinct cases"):
        p.draw([cases[0], item(5), *controls], ["puzzle"], 2)


def test_legacy_aliases_and_digest_collisions_are_excluded_without_double_counting():
    legacy = Box(sources={"legacy-en01": Box(sha256="a" * 64)})
    alias = p.exposures("legacy-en01-1111111111", legacy)
    other = p.exposures("g8-r" + "a" * 14 + "-2222222222", legacy)
    same_piece = p.exposures("g9-r" + "b" * 14 + "-1111111111", legacy)
    assert alias & other == {("document", "a" * 14)}
    assert alias & same_piece == {("span", "1" * 10)}
    blocked = replace(item(1), tokens=alias, excluded=("prior1", "prior2"))
    summary = population_audit({1: blocked}, {"prior1": other, "prior2": same_piece})
    assert summary["groups"]["cases"]["excluded_once"] == 1
    assert summary["by_exclusion"]["prior1"]["match_kinds"] == {"document": 1}
    with pytest.raises(ValueError, match="No matched control"):
        p.draw(
            [replace(item(1), tokens=alias), replace(item(2, outcome=p.CONTROL), tokens=other)],
            ["puzzle"],
            1,
        )
    with pytest.raises(ValueError, match="Unknown legacy"):
        p.exposures("missing-0123456789", legacy)


def test_masking_preserves_exact_text_and_hides_all_linkage():
    rows = [item(1), item(2, outcome=p.CONTROL)]
    candidates = {
        r.key: Box(
            fragment=Box(text=f"sample passage {i}", span=Box(sha256=str(i))),
            row=Box(note=Box(statement=f"sample statement {i}"), source=Box(sha256=str(i))),
        )
        for i, r in enumerate(rows)
    }
    masked, links = p.panel_records([rows], candidates)
    assert all(set(x) == {"id", "passage", "statement"} for x in masked)
    assert {x["id"] for x in masked} == {x["id"] for x in links}
    assert all(
        x["passage"] == candidates[link["key"]].fragment.text
        for x in masked
        for link in links
        if x["id"] == link["id"]
    )
    assert all(r.key.encode() not in p.encode(masked) for r in rows)
    linkage_check(links, [rows])
    links[0]["pair"] = 2
    with pytest.raises(ValueError, match="Linkage"):
        linkage_check(links, [rows])


def test_passage_verification_checks_app_bytes_and_utf8(tmp_path):
    body = "prefix \u00e9xtra words"
    fragment = "\u00e9xtra"
    start = len(b"prefix ")
    span = Span(start=start, end=start + len(fragment.encode()), sha256=p.digest(fragment.encode()))
    document = p.digest(body.encode())
    source = Box(
        game="g1",
        channel="review",
        language="english",
        sha256=document,
        resolves=lambda raw: p.digest(raw) == document,
    )
    key = f"g1-r{document[:14]}-{span.sha256[:10]}"
    pack = Box(games={}, catalog={1: Box(title="Game")}, sources={})
    row = replace(item(1), key=key, tokens=p.exposures(key, pack))
    excerpt = Box(
        source=source,
        game="Game",
        key=key,
        genre=row.genre,
        span=span,
        stratum=row.sample,
        text=fragment,
    )
    note = Box(key=key, digest=document, span=span)
    candidate = Box(fragment=excerpt, row=Box(app=1, note=note, source=source, sample=row.sample))
    path = tmp_path / "1" / "en-up.json"
    path.parent.mkdir()
    page = dict(
        app=1,
        stream="en-up",
        records=[dict(text=body, sha256=document, channel="review", language="english")],
    )
    path.write_text(json.dumps(page))
    p.verify_passage(row, candidate, pack, tmp_path)
    source.game = "g2"
    with pytest.raises(ValueError, match="subject"):
        p.verify_passage(row, candidate, pack, tmp_path)
    source.game = "g1"
    split = body.encode()[start + 1 : span.end]
    excerpt.span = note.span = Span(start=start + 1, end=span.end, sha256=p.digest(split))
    altered = replace(
        row, tokens=frozenset({("document", document[:14]), ("span", note.span.sha256[:10])})
    )
    with pytest.raises(ValueError, match="UTF-8"):
        p.verify_passage(altered, candidate, pack, tmp_path)
    excerpt.span = note.span = span
    page["records"][0]["text"] += " changed"
    path.write_text(json.dumps(page))
    with pytest.raises(ValueError, match="digest"):
        p.verify_passage(row, candidate, pack, tmp_path)


def test_coverage_uses_distinct_sources_and_does_not_measure_quality():
    cases = [item(1), item(1), item(2, app=2), item(3, app=3)]
    result = ceilings({1, 2, 3, 4}, {1: 0, 2: 1, 3: 9, 4: 0}, cases)
    assert result["possible_extra_documents"] == 3
    assert result["zero_now"] == 2 and result["zero_to_any_max"] == 1
    assert result["newly_at_2_max"] == result["one_to_multiple_max"] == 1
    assert result["newly_at_10_max"] == 1
    with pytest.raises(ValueError, match="Non-case"):
        ceilings({1}, {1: 0}, [item(1, outcome=p.CONTROL)])


def test_the_protocol_and_private_draw_are_immutable(tmp_path):
    assert p.digest((p.HERE / "protocol.md").read_bytes()) == p.PROTOCOL
    path = tmp_path / "panel.jsonl"
    p.same_or_new(path, b"private")
    assert path.stat().st_mode & 0o077 == 0
    p.same_or_new(path, b"private")
    with pytest.raises(ValueError, match="Different frozen"):
        p.same_or_new(path, b"different")
    assert path.read_bytes() == b"private"
