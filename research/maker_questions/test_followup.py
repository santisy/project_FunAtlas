"""Protect the difference between a search hit, a checked source and a writer citation."""

from copy import deepcopy
from hashlib import sha256
from types import SimpleNamespace

import pytest

from scripts.studio.field.audit import lines, tsv
from scripts.studio.field.depth_audit import audit
from scripts.studio.field.replay import read

from . import probe, recover, rewrite
from .coverage import rows, summarize
from .reader import extra_fields, followup, record
from .run import HERE, questions
from .score import evaluate, mask, replay
from .trace import CUES, candidate

EXPECTED = "25cb8a5c628580265c5b4da28390d3e09bcdc66bdcc2bcb625527788da62341e"


@pytest.fixture(scope="module")
def chain():
    original, one, two, _ = audit()
    state = recover.apply(recover.apply(original, one), two)
    extra = probe.decode((recover.DEST / "update.json").read_bytes())
    child = recover.apply(state, extra)
    return original, one, two, state, extra, child


def test_complete_score_and_mask_replay(chain):
    base, _, _, state, _, _ = chain
    items = questions()
    seed, paths, answers, proof = replay(HERE, (base.pack, state.pack), items)
    panels, mapping = mask(items, seed, paths, answers, state.pack)
    summary = evaluate(HERE, panels, mapping, answers, paths, proof)
    assert summary == read(HERE / "summary.json")
    assert summary["unique_sources"] == 220
    assert all(summary["all"][k]["passed"] == 1 for k in ("base", "update"))
    assert summary["all"]["uncited"] == ["m01"]
    for side, expected in (
        ("answers", "5361ee60fe7ad550b835c385a3b8295f7cf9e4599ee4311b8dbd2edaceb1f713"),
        ("sources", "cd5893a2556eaf7446066de14a602e86e65829619a89cd45104a820ca721e4c1"),
    ):
        assert sha256((HERE / f"{side}.tsv").read_bytes()).hexdigest() == expected


def test_document_and_topic_counts(chain):
    base, _, _, state, _, _ = chain
    all_titles = list(rows(base.pack, state.pack))
    total = summarize(all_titles)
    assert (total["games"], total["with_players"], total["with_one"]) == (7300, 4099, 1975)
    assert (total["base_at_target"], total["at_target"]) == (245, 336)
    assert (total["steam_notes"], total["discussion_notes"], total["player_notes"]) == (
        13848,
        205,
        14053,
    )
    assert total["base_player_notes"] + total["added_reviews"] == total["player_notes"]
    assert total["condition_and_response"] == 594
    assert total["with_condition_and_response"] == 481


def test_archive_must_match_and_cannot_overwrite(tmp_path, chain):
    base, one, two, state, extra, child = chain
    out = tmp_path / "history"
    with pytest.raises(ValueError, match="checksum"):
        recover.save_chain(out, "0" * 64, base, one, two, extra)
    assert not out.exists()
    path = recover.save_chain(out, EXPECTED, base, one, two, extra)
    assert len(list(out.iterdir())) == 3
    assert path.read_bytes() == (recover.DEST / "update.json").read_bytes()
    with pytest.raises(FileExistsError):
        recover.save_chain(out, EXPECTED, base, one, two, extra)
    assert len(child.pack.notes) - len(state.pack.notes) == 4
    assert state.high_water == child.high_water == {}


def test_history_excludes_previous_decisions_and_repeated_passages(chain):
    _, _, _, state, extra, _ = chain
    groups, queue = recover.inspect(state.pack)
    assert list(groups) == list(CUES)
    assert len(queue) == 10
    assert sum(row.get("direct", 0) for row in groups.values()) == 11
    assert all(not r["exact_window"] and not r["retained"] for r in queue.values())
    assert {r.note.key for r in extra.observations} <= queue.keys()
    assert len(list(tsv(recover.DEST / "review.tsv"))) == 4
    charges, decisions = recover.ledger(
        state.pack, read(recover.DEST / "selection.json"), directory=recover.DEST
    )
    assert recover.amounts(charges, charges)["requests"] == 49
    assert recover.reviewed_update(state, decisions, recover.DEST)[0] == extra


def test_trace_keeps_source_offsets_and_rejects_unsafe_windows():
    body = "Title\nUnrestricted undo made me curious enough to try different paths through the whole puzzle."
    score, _, _, negative, s = candidate("m01", body)
    assert score >= 1 and body[-negative:].startswith(s)
    assert (
        candidate(
            "m01", "I liked the puzzle because of the unlimited moves and freedom to experiment."
        )
        is None
    )
    assert (
        candidate(
            "m01",
            "I really liked unlimited undo and trying many ways to win, see https://example.org.",
        )
        is None
    )


def test_rollback_proof_and_changed_rankings(chain):
    _, _, _, parent, _, child = chain
    req = [r for r in lines(HERE / "turns.jsonl") if r.get("arm") == "update"]
    report = read(recover.DEST / "retrieval.json")
    result = probe.check(parent.pack, child.pack, req, report)
    assert result["changed"] == ["m01", "m13"]
    assert list(result["entered"]) == ["m01"]
    assert sorted(result["entered"]["m01"].values()) == [1, 5]
    with pytest.raises(ValueError, match="index report"):
        probe.check(parent.pack, child.pack, req, dict(report, parent_restored=False))
    altered = deepcopy(report)
    altered["after"]["m01"] = [report["after"]["m13"][0]]
    with pytest.raises(ValueError, match="scope"):
        probe.check(parent.pack, child.pack, req, altered)


def test_followup_answers_are_bound_to_real_inputs(chain, monkeypatch):
    _, _, _, parent, _, child = chain
    req = [r for r in lines(HERE / "turns.jsonl") if r.get("arm") == "update"]
    monkeypatch.setattr(rewrite, "inputs", lambda: (parent.pack, child.pack, req))
    path = recover.DEST / "writer.jsonl"
    rewrite.verify(path)
    first, data = next(rewrite.plan())
    bad = SimpleNamespace(
        fingerprint=rewrite.FINGERPRINT, model=rewrite.MODEL, input_sha256="0" * 64
    )
    with pytest.raises(ValueError, match="request"):
        rewrite.replay_turn(first, data, lambda _: bad)
    results = list(lines(path))
    assert len(results) == 12
    for result in results:
        key = result["answer"]["references"][0]["key"]
        if result["id"] == "m13":
            assert child.pack.apps[key] == 374780
        else:
            assert child.pack.apps[key] == (618470 if result["arm"] == "after" else 3649920)
    assert followup().count('class="item"') == 12


def test_text_is_escaped_and_grading_inputs_are_disclosed():
    sample = extra_fields(dict(genre="puzzle", experience=dict(stance="<tag>")))
    assert "&lt;tag&gt;" in sample and "hidden during grading" in sample
    text = record(dict(game="<br>", statement="<script>", limit="&", key="a<b"))
    assert "<script>" not in text and "&lt;script&gt;" in text
