"""Regression tests for complete offline paths, experiment inputs and publication drift."""

import json
import os

import pytest

from funatlas.studio.revision import diff
from scripts.studio.arms import initial_input
from scripts.studio.evolution import edited
from scripts.studio.host import ALLOWED
from scripts.studio.isolation import FIXTURE, manifest, materialize
from scripts.studio.lab import host_audit, saved
from scripts.studio.portable import atlas, secure, tidepost
from scripts.studio.release import RESULTS


def test_offline_labels_and_transport_evidence():
    report = saved()
    assert report["model_turns"] == 0 and report["hidden_rejected"]
    assert report["mcp_calls"] == 9
    assert report["viewer_actions"] >= 200
    assert "turn/start" not in ALLOWED


def test_no_remote_asset_loads_or_dynamic_eval():
    for html in [atlas(), tidepost()]:
        assert "default-src 'none'" in html and "connect-src 'none'" in html
        assert "unsafe-inline" not in html and "unsafe-eval" not in html
        assert "<script src" not in html and "<link rel=" not in html
    with pytest.raises(ValueError):
        secure("@CSP@@STYLE@@SCRIPTS@", "body{}", ["</script>"])


def test_reference_inputs_are_identical_but_independent(tmp_path):
    a = tmp_path / "a"
    b = tmp_path / "b"
    first = materialize(FIXTURE, a)
    second = materialize(FIXTURE, b)
    assert first == second and initial_input(a) == initial_input(b)
    for item in first:
        left, right = a / item["path"], b / item["path"]
        assert not left.samefile(right)
        assert item["mode"] == 0o644
    (a / "style-phone.png").write_bytes(b"changed")
    assert manifest(b) == second and manifest(a) != second
    with pytest.raises(ValueError):
        initial_input(a)


def test_reject_shared_or_external_files(tmp_path):
    source = tmp_path / "root"
    source.mkdir()
    file = tmp_path / "other"
    file.write_text("do not include")
    for action in [os.link, os.symlink]:
        action(file, source / "alias")
        with pytest.raises(ValueError):
            manifest(source)
        (source / "alias").unlink()
    (source / "large").write_text("123456789")
    with pytest.raises(ValueError):
        manifest(source, max_bytes=8)


@pytest.mark.parametrize("key", ["prompt", "image", "interface", "ablation", "controls", "rpc"])
def test_reject_bad_parity_receipts(key):
    record = json.loads((RESULTS / "codex.json").read_bytes())
    if key == "prompt":
        record["common"]["prompt_sha256"] = "0" * 64
    if key == "image":
        record["common"]["references"][0]["bytes"] += 1
    if key == "interface":
        record["common"]["probe"]["interfaces"].append("eth0")
    if key == "ablation":
        record["model_turns"] = 1
    if key == "controls":
        record["control"]["tools"].append("unexpected")
    if key == "rpc":
        record["treatment"]["requests"].append("turn/start")
    with pytest.raises(ValueError):
        host_audit(record)


def test_impact_of_text_and_scope_changes(pack, tmp_path):
    assert not diff(pack, pack).review_plans
    wording = diff(pack, edited(tmp_path, "statement"))
    condition = diff(pack, edited(tmp_path, "limit"))
    assert wording.review_plans == condition.review_plans == ["opening"]
    assert wording.passages_requiring_encoding == 1
    assert condition.passages_requiring_encoding == 0
    assert not wording.changed_sources
