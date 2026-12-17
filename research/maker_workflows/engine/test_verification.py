"""Negative controls for the exported evidence. Run inside a copy of the archive."""

import json
import shutil
from hashlib import sha256
from pathlib import Path

import pytest

from . import decisions, free_orders, grades, orders, standalone

HERE = Path(__file__).parent
ROOT = grades.ROOT


@pytest.fixture
def panel(tmp_path):
    path = tmp_path / "bridge-source"
    shutil.copytree(ROOT / "bridge-source", path)
    grades.read_panel(path)
    return path


@pytest.mark.parametrize(
    "mutation,label",
    [
        ("missing", "duplicate judgment"),
        ("duplicate", "duplicate judgment"),
        ("impossible", "Contradictory reading"),
        ("flip", "Score mismatch"),
        ("erase_comment", "Invalid judgment"),
    ],
)
def test_ballot_changes_are_rejected(panel, mutation, label):
    f = panel / "alpha/grades.tsv"
    rows = f.read_text().splitlines()
    if mutation == "missing":
        rows.pop()
    elif mutation == "duplicate":
        rows.append(rows[1])
    else:
        row = rows[1].split("\t")
        if mutation == "impossible":
            row[1:4] = ["1", "0", "0"]
        if mutation == "flip":
            row[1:4] = ["0", "0", "1"] if row[3] == "0" else ["0", "1", "0"]
        if mutation == "erase_comment":
            row[4] = ""
        rows[1] = "\t".join(row)
    f.write_text("\n".join(rows) + "\n")
    with pytest.raises(ValueError, match=label):
        grades.read_panel(panel)


def test_displayed_text_and_assignment_are_bound(panel):
    f = panel / "beta/panel.json"
    rows = grades.read(f)
    rows[0]["question"] += " Additional premise"
    f.write_text(json.dumps(rows))
    with pytest.raises(ValueError, match="Panel hash"):
        grades.read_panel(panel)


def test_changed_randomization_is_rejected(panel):
    path = panel / "seal.json"
    data = grades.read(path)
    data["seed"] = "replaced seed"
    path.write_text(json.dumps(data))
    with pytest.raises((ValueError, KeyError)):
        grades.read_panel(panel)


def test_more_client_hits_cannot_override_a_failed_risk_check():
    report = grades.read(HERE / "results.json")
    decision = decisions.evaluate(report["panels"])["client_rank_fusion"]
    assert decision["checks"]["gain"]
    assert not decision["checks"]["unsupported"]
    assert not decision["passed"]


def test_tied_ranks_and_position_against_unrelated_keys():
    raw = grades.read(orders.ORDERS)
    scores = orders.scores(raw["bridge"]["t05"])["cosine_fused"]
    target = grades.read(ROOT / "bridge/retrieval.json")["cases"]["t05"]["target"]
    ranked = sorted(scores, key=lambda k: (-scores[k], k))
    assert scores[target] == scores[ranked[20]] == 1 / 61
    assert ranked[20] < target == ranked[21]
    assert sum(t > scores[target] for t in scores.values()) == 20


@pytest.mark.parametrize("field", ["vector", "text"])
def test_duplicate_rank_vote_is_rejected(field):
    raw = grades.read(orders.ORDERS)["bridge"]["t05"]
    data = raw["rows"][0][field]
    data[1] = data[0]
    with pytest.raises(ValueError, match="Repeated key"):
        orders.scores(raw)


def test_equal_token_totals_do_not_mask_modified_model_output(tmp_path):
    calls = tmp_path / "calls"
    sample = calls / "example" / "one.json"
    sample.parent.mkdir(parents=True)
    reply = dict(
        model="demo",
        fingerprint="version",
        content="original",
        usage=dict(prompt_tokens=5, prompt_cache_hit_tokens=2, completion_tokens=1),
        finish="stop",
    )
    sample.write_text(json.dumps(dict(reply=reply)))
    report = dict(
        finance=dict(
            model="demo",
            fingerprint="version",
            cap_units=500_000_000,
            units_per_cny=100_000_000,
            receipts_sha256=grades.fp(
                {"example/one.json": sha256(sample.read_bytes()).hexdigest()}
            ),
            total=dict(
                calls=1,
                finish={"stop": 1},
                prompt_tokens=5,
                cached_tokens=2,
                output_tokens=1,
                peak_units=1408,
            ),
            by_study=dict(example=dict(calls=1)),
        )
    )
    assert standalone.receipts(calls, report) == (1, 1408)
    reply["content"] = "changed"
    sample.write_text(json.dumps(dict(reply=reply)))
    with pytest.raises(ValueError, match="Receipt hash mismatch"):
        standalone.receipts(calls, report)


@pytest.mark.parametrize("bad_name", ["../note", "alias", "/wrong/file"])
def test_manifest_must_not_follow_a_link_or_escape(tmp_path, bad_name):
    owned = tmp_path / "root"
    owned.mkdir()
    (tmp_path / "note").write_bytes(b"outside")
    (owned / "alias").symlink_to(tmp_path / "note")
    path = owned / "SHA256SUMS"
    path.write_text(f"{sha256(b'outside').hexdigest()}  {bad_name}\n")
    with pytest.raises(ValueError, match="Invalid file entry"):
        standalone.verify_manifest(path)


@pytest.fixture(scope="module")
def retry_window():
    q, scope, inputs, final = next(entry for entry in free_orders.windows() if entry[0] == "n05")
    rows = grades.read(free_orders.PATH)[q][1]
    accepted = grades.read(ROOT / "exposure/score.json")["cases"][q]["accepted"]
    assert final == 0 and len(inputs) == 2
    return free_orders.snapshot.load().pack, scope, inputs[1], rows, accepted


def test_retry_window_does_not_present_hypothetical_records_as_seen(retry_window):
    trace = free_orders.trace(*retry_window)
    assert len(trace["records"]) == 2
    first, second = trace["records"]
    assert first["text"] == [None] and first["vector"] == [7]
    assert first["value"] == 1.5 / 11
    assert first["weighted"] == 10 and first["extended"] == 15
    assert first["shown"] is None
    assert second["weighted"] is second["shown"] is second["extended"] is None


def test_diversity_discount_changes_the_last_slot(retry_window):
    trace = free_orders.trace(*retry_window)
    passed_over = trace["records"][0]["remaining"]
    winner = trace["last"]
    assert winner["base"] == pytest.approx(0.1)
    assert passed_over["same_kind"] == 7 and passed_over["repetitions"] == 2
    assert passed_over["same_game"] == passed_over["same_document"] == 0
    assert passed_over["priority"] == pytest.approx((1.5 / 11) / 1.7 / 1.3)
    assert winner["priority"] == pytest.approx(0.1 / 1.3)
    assert passed_over["base"] > winner["base"]
    assert passed_over["priority"] < winner["priority"]


def test_reject_a_changed_retry_even_if_the_result_was_discarded(retry_window):
    pack, scope, inputs, rows, accepted = retry_window
    first, phrases, keys = inputs
    reversed_input = (first, phrases, list(reversed(keys)))
    with pytest.raises(ValueError, match="Different input after diversity"):
        free_orders.trace(pack, scope, reversed_input, rows, accepted)


def test_reject_an_unrelated_phrase_attached_to_the_same_results(retry_window):
    pack, scope, inputs, rows, accepted = retry_window
    changed = [dict(rows[0], phrase="a different lookup")]
    with pytest.raises(ValueError, match="Changed search"):
        free_orders.trace(pack, scope, inputs, changed, accepted)


def test_reports_do_not_convert_extra_retrieval_into_supported_answers():
    result = grades.read(HERE / "results.json")
    free = result["free_orders"]
    assert free["counts"]["questions"] == 42
    assert free["counts"]["unresolved"] == 30
    assert free["counts"]["attempts"] == 66
    assert free["counts"]["extra_seen"] == 0
    assert free["depth"]["10"] == free["counts"]["final_shown"] == 7
    assert free["depth"]["24"] == 8
    assert free["counts"]["cited"] == 4
