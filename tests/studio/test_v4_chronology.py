"""Synthetic passages and timestamps exercise both editorial checks and runtime filtering."""

import json
from dataclasses import replace
from hashlib import sha256

import pytest

from funatlas.studio.depth import current_pack
from funatlas.studio.fieldwork import Observation, expanded_pack
from funatlas.studio.records import ChangeLink, ViewLink
from funatlas.studio.timeline import YEAR, ChangeQuery, gap, inspect_changes, separation
from scripts.studio.field import chronology, chronology_audit
from scripts.studio.field.annotation import reading
from scripts.studio.field.capture import digest
from scripts.studio.field.release import Registry, snapshot
from scripts.studio.field.replay import Candidate
from scripts.studio.field.selection import choices, source_for
from tests.studio.test_v4_field import APP, DATE, TEXT, candidate, reply

BASE = 1_700_000_000
PATCH = "New economy patch\nThe price to reroll the shop now starts at 1 gold and increases with each use."
OP = "same_operation"
SUBJECT = "shop reroll price"


def test_json_mode_is_declared_without_relying_on_source_text():
    for prompt in (chronology.MATCH, chronology.CHECK):
        assert "json" in prompt.lower() and '{"rows":' in prompt


def dated_review(positive=False):
    item = candidate(positive)
    created = BASE - (86400 if positive else 0)
    src = item.row.source.model_copy(update={"created": created, "updated": created})
    return Candidate(
        replace(item.fragment, source=src), item.row.model_copy(update={"source": src})
    )


def announcement():
    info = {
        "channel": "announcement",
        "language": "unknown",
        "created": BASE + 86400,
        "updated": None,
        "gid": "10000000",
        "sha256": digest(PATCH),
        "text": PATCH,
    }
    source = source_for("spire", info, DATE.isoformat())
    frag = next(choices(source, PATCH, "patch", set(), []))
    record = reading(
        frag,
        ["economy", "shop", "price", "Shop refreshes start at one gold and get more expensive."],
    )
    return Candidate(
        frag,
        Observation(
            app=APP, source=source, note=record.note, transition=record.transition, sample="patch"
        ),
    )


def test_dates_require_an_unedited_review_and_different_utc_days():
    review, update = dated_review().row.source, announcement().row.source
    assert separation(review, update) == -86400
    assert separation(candidate().row.source, update) is None
    assert separation(update, review) is None
    assert separation(review, update.model_copy(update={"game": "other"})) is None
    for delta, expected in [
        (1, None),
        (YEAR, -YEAR),
        (YEAR + 1, None),
        (-86400, 86400),
        (-YEAR, YEAR),
    ]:
        assert separation(review, update.model_copy(update={"created": BASE + delta})) == expected


@pytest.fixture
def edition(tmp_path):
    registry = Registry(current_pack(), set())
    entries = [dated_review(), dated_review(True), announcement()]
    for item in entries:
        assert registry.register(item) == "published"
    root = tmp_path / "pack"
    root.mkdir()
    metadata = snapshot(root, registry)
    neg, pos, change = [i.fragment.key for i in entries]
    views = ViewLink(mechanic=SUBJECT, positive=pos, negative=neg)
    content = (views.model_dump_json() + "\n").encode()
    (root / "views.jsonl").write_bytes(content)
    (root / "comparisons.jsonl").write_bytes(b"")
    metadata = metadata.model_copy(update={"views": 1, "views_sha256": sha256(content).hexdigest()})
    (root / "manifest.json").write_text(metadata.model_dump_json())
    pack = expanded_pack(root)
    return (
        root,
        pack,
        {item.fragment.key: item.fragment.text for item in entries},
        ChangeLink(review=neg, change=change, mechanic=SUBJECT, relation=OP),
    )


def test_editorial_receipts_filter_and_exact_replay(edition, tmp_path):
    root, pack, texts, pair = edition
    jobs = list(chronology.batches(pack, texts))
    assert len(jobs) == 1 and len(jobs[0][1]) == 2
    pos = jobs[0][1].index(pair.review)
    log = tmp_path / "chronology.jsonl"
    editor = tmp_path / "review.tsv"
    (tmp_path / "receipts").mkdir()

    def call(stage, body):
        supplied = json.loads(body["messages"][1]["content"])
        assert "1700000000" not in str(supplied) and "Announcement 20" not in str(supplied)
        if stage.endswith("check"):
            assert supplied["review"]["passage"] == TEXT
            return reply(
                body,
                json.dumps(
                    {"rows": [[0, OP, "spending my last coin", "price to reroll the shop"]]}
                ),
            )
        return reply(body, json.dumps({"rows": [[pos, OP, SUBJECT]]}))

    record = chronology.compare(jobs[0], pack, texts, tmp_path, call)
    assert chronology.compare(jobs[0], pack, texts, tmp_path, None) == record
    data = json.dumps(record)
    assert TEXT not in data and "spending my last coin" not in data
    log.write_text(data + "\n")
    header = "change\treview\tdecision\treason\n"
    editor.write_text(header)
    with pytest.raises(ValueError, match="editorial"):
        chronology_audit.verify(pack, texts, log, editor)
    editor.write_text(header + f"{pair.change}\t{pair.review}\treject\tlabel\n")
    assert not chronology_audit.verify(pack, texts, log, editor)[0]
    editor.write_text(header + f"{pair.change}\t{pair.review}\tretain\t{OP}\n")
    out = tmp_path / "final"
    report = chronology_audit.publish(root, log, editor, out)
    assert report["eligible"] == 2 and report["review_first"] == report["linked"] == 1
    final = expanded_pack(out)
    assert final.timeline == (pair,) and final.stats()["change_links"] == 1
    assert final.revision != pack.revision
    broken = json.loads(data)
    broken["calls"][0]["input_sha256"] = "0" * 64
    log.write_text(json.dumps(broken))
    with pytest.raises(ValueError, match="request"):
        chronology_audit.verify(pack, texts, log, editor)
    (out / "timeline.jsonl").write_text("")
    with pytest.raises(ValueError, match="digest"):
        expanded_pack(out)


def test_queries_and_project_exclusions(edition):
    _, pack, _, link = edition
    pack = replace(pack, timeline=(link,))

    def results(**kwargs):
        return inspect_changes(pack, pack.revision, ChangeQuery(**kwargs))

    page = results(query="reroll price", app=APP, relation=OP, review_timing="earlier")
    assert page.total == 1 and page.links[0].gap_seconds == 86400
    assert page.links[0].review.key == link.review and page.links[0].change.key == link.change
    assert results(key=link.change).links == results(key=link.review).links == page.links
    assert not results(query="climbing").total and not results(review_timing="later").total
    assert not results(relation="related_obstacle").total and not results(offset=1).links
    for key in (link.review, link.change):
        assert not inspect_changes(pack, pack.revision, ChangeQuery(), excluded=(key,)).total
    with pytest.raises(ValueError):
        results(key="not-here")
    with pytest.raises(ValueError):
        results(query="the")
    with pytest.raises(ValueError):
        results(limit=True)
    with pytest.raises(ValueError):
        gap(pack, link.change, link.review)


def test_unsafe_ambiguous_or_unanchored_model_matches_are_skipped():
    def parse(rows):
        return list(chronology.proposals(json.dumps({"rows": rows}), "changed", ["rated"]))

    good = [0, OP, SUBJECT]
    [link] = parse([good])
    for row in [
        [False, OP, SUBJECT],
        [0, OP, "fixed reroll prices"],
        [0, "maybe", SUBJECT],
        [0, OP, "help www.test"],
    ]:
        assert not parse([row])
    assert not parse([good, good])

    def cues(row):
        return chronology.anchors(
            json.dumps({"rows": [row]}),
            link,
            "\u5546\u5e97\u5237\u65b0\u4ef7\u683c\u592a\u8d35",
            "Shop reroll costs one coin.",
        )

    assert len(cues([0, OP, "\u5237\u65b0\u4ef7\u683c\u592a\u8d35", "Shop reroll costs"])) == 2
    for bad in [
        [0, OP, "\u5237\u65b0", "Shop reroll costs"],
        [0, OP, "\u5237\u65b0\u4ef7\u683c\u592a\u8d35", "Shop reroll"],
        [0, OP, "Shop reroll costs", "\u5237\u65b0\u4ef7\u683c\u592a\u8d35"],
        [0, "related_obstacle", "\u5237\u65b0\u4ef7\u683c\u592a\u8d35", "Shop reroll costs"],
        [0, "reject"],
    ]:
        assert not cues(bad)
