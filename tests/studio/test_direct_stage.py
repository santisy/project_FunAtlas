"""A census can add individually read claims. It can never change a failed sample."""

from copy import deepcopy
from types import SimpleNamespace

import pytest

from research.data_recovery import (
    alternate_audit,
    alternate_pass,
    direct_stage,
    news_draw,
    public_edition,
    single_audit,
    single_stage,
)
from research.data_recovery.receipts import canonical
from scripts.studio.field.selection import clean_key
from tests.studio.test_single_audit import NO, YES, source_row


def trial():
    ref, result, source = source_row()
    ref["pool"] = "alternate"
    batch = [(ref, result, source)]
    summary = dict(
        ready=True,
        rows=4,
        routes=dict(prioritize=1, retain=3),
        priority=dict(rows=1, outcomes={"supported": 1}),
    )
    return batch, summary


def grades(wave, pair):
    ref, result, source = source_row()
    if wave == "alternate":
        ref["pool"] = "alternate"
    if wave == "remainder":
        result["independent"] = dict(scores=[1], request="f" * 64)
        result["scope"]["key"] = ref["item"]
    uid = single_audit.mask(wave, ref["item"])
    return [(ref, result, source)], {uid: {}}, {uid: pair}


@pytest.mark.parametrize("wave", ["remainder", "depth", "tail", "earlier", "alternate"])
def test_direct_supplement_requires_complete_agreement_and_preserves_panel_id(wave):
    for decision in (YES, NO):
        triples, eligible, votes = grades(wave, (YES, decision))
        entries, sources, repeated = direct_stage.select(wave, triples, eligible, votes, set())
        assert not repeated
        assert bool(entries) == bool(sources) == (decision == YES)
        if entries:
            obj, _, line = entries[0]
            assert line[4] == wave
            assert line[5] == single_audit.mask(wave, obj.note.key) == next(iter(votes))
            assert len(line) == (12 if wave == "remainder" else 11)
            assert entries[0][0].source.sha256 == sources[0]["source"]["sha256"]


def test_repetition_can_only_reduce_the_direct_release():
    triples, eligible, votes = grades("depth", (YES, YES))
    previous = {clean_key(triples[0][1]["proposal"]["statement"])}
    entries, sources, repeated = direct_stage.select("depth", triples, eligible, votes, previous)
    assert not entries and not sources and repeated == list(eligible)
    with pytest.raises(ValueError, match="Incomplete census"):
        direct_stage.select("depth", triples, eligible, {}, set())
    with pytest.raises(ValueError, match="Unexpected census"):
        direct_stage.select("depth", triples * 2, eligible, votes, set())
    with pytest.raises(ValueError, match="Lost"):
        direct_stage.select("depth", [], eligible, votes, set())


def test_controls_and_unknown_panel_ids_never_enter_a_census():
    triples, eligible, votes = grades("earlier", (YES, YES))
    triples[0][0]["route"] = "retain"
    with pytest.raises(ValueError, match="Control"):
        direct_stage.select("earlier", triples, eligible, votes, set())
    assert public_edition.panel_name("census-early") == "census-early"
    assert public_edition.panel_name("census-remainder") == "remainder"
    with pytest.raises(ValueError, match="Unknown"):
        direct_stage.workflow("census-early")


def test_publishable_set_is_exactly_unanimous_minus_repeated(monkeypatch):
    votes = {"a": (YES, YES), "b": (YES, YES), "c": (YES, NO)}
    report = dict(counts=dict(eligible=3, paired=2, withheld=1))
    module = SimpleNamespace(public=lambda wave: (report, dict.fromkeys(votes), votes))
    monkeypatch.setattr(direct_stage, "workflow", lambda name: (module, "remainder"))
    monkeypatch.setattr(direct_stage, "proof", lambda name: {})
    meta = dict(
        format=direct_stage.FORMAT,
        stage="census-remainder",
        individual=True,
        proof={},
        repeated=["b"],
        counts=dict(passed=1, held=1, repeated_claim=1),
    )
    assert set(direct_stage.public("census-remainder", meta)[1]) == {"a"}
    for wrong in (["c"], [], ["b", "b"]):
        with pytest.raises(ValueError, match="omitted"):
            direct_stage.public("census-remainder", dict(meta, repeated=wrong))


def test_no_missing_alternate_rows_or_displaced_sources():
    batch, summary = trial()
    with pytest.raises(ValueError, match="Incomplete"):
        alternate_audit.complete([], summary)
    with pytest.raises(ValueError, match="Incomplete"):
        alternate_audit.complete(batch, dict(summary, ready=False))
    ref, result, source = deepcopy(batch)[0]
    ref["pool"] = "fresh"
    with pytest.raises(ValueError, match="unexpected"):
        alternate_audit.complete([(ref, result, source)], summary)


@pytest.mark.parametrize("approved", [True, False])
def test_private_reading_roundtrip_and_public_replay(approved, monkeypatch, tmp_path):
    batch, summary = trial()
    monkeypatch.setattr(alternate_pass, "replay", lambda: (batch, summary))
    output = tmp_path / "cost.json"
    output.write_bytes(canonical(summary) + b"\n")
    monkeypatch.setattr(alternate_pass, "OUTPUT", output)
    monkeypatch.setattr(alternate_audit, "AUDITS", tmp_path / "public")
    monkeypatch.setattr(news_draw, "ROOT", tmp_path / "private")
    alternate_audit.run("alternate", packets=True, write=True)
    candidate = batch[0]
    uid = single_audit.mask("alternate", candidate[0]["item"])
    folder = tmp_path / "private/audit/census-alternate-1"
    assert uid in (folder / "packet.jsonl").read_text()
    with pytest.raises(ValueError, match="reader"):
        alternate_audit.run("alternate", write=True)
    for label in ("a", "b"):
        support = int(label == "a" or approved)
        (folder / f"{label}.tsv").write_text(
            f"id\tsupport\tuseful\tfields\treason\n{uid}\t{support}\t1\t1\tTest fixture only\n"
        )
    selected, counts = alternate_audit.run("alternate", write=True)
    assert selected == batch and counts["paired"] == int(approved)
    assert counts["withheld"] == int(not approved)
    report, rows, pairs = alternate_audit.public("alternate")
    assert report["counts"] == counts and pairs[uid][1][-1] == int(approved)
    item, screen, line = single_stage.convert("alternate", *candidate[:2], True, candidate[2])
    row = dict(zip(single_stage.FIELDS, line, strict=True))
    fingerprint = public_edition.observation(item, screen, row)
    single_stage.verify_entry(item, row, rows[uid], fingerprint)
    with pytest.raises(ValueError, match="incorrect"):
        single_stage.verify_entry(item, dict(row, draft="a" * 64), rows[uid], fingerprint)
    table = alternate_audit.paths("alternate")[2]
    table.write_bytes(table.read_bytes().replace(b"\t1", b"\t0", 1))
    with pytest.raises(ValueError, match="Changed"):
        alternate_audit.public("alternate")
