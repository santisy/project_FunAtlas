"""Exercise offline reporting against the shipped projection and its public votes."""

import re
from pathlib import Path

import pytest

from funatlas.studio import snapshot
from research.data_recovery import index_report, link_audit, link_report, link_stage
from research.data_recovery.receipts import canonical, digest


@pytest.fixture(scope="module")
def release():
    return snapshot.load()


def test_published_report_replays_offline(release, monkeypatch):
    monkeypatch.setattr(snapshot, "load", lambda: release)
    monkeypatch.setattr(link_stage, "run", lambda *a, **kw: pytest.fail("Unexpected extraction"))
    monkeypatch.setattr(
        link_audit, "run", lambda *a, **kw: pytest.fail("Unexpected private replay")
    )
    body = link_report.render()
    assert body.encode() == link_report.REPORT.read_bytes()
    assert "545/1,443 (37.8%) | 107/652 (16.4%) | 491 | 0 | 54 | 478/1,065 (44.9%)" in body
    assert "652/1,443 (45.2%) | 184/1,443 (12.8%)" in body
    assert "652/652 (100.0%) | 576/652 (88.3%) | 545/652 (83.6%) | 39/652 (6.0%)" in body
    assert "163/184 (88.6%) | 79/163 (48.5%) | 53/163 (32.5%) | 9/163 (5.5%)" in body
    assert "53 controls both readers fully endorsed" in body
    assert "Both rates fell below those marks in `remainder`" in body
    assert "2,323 | 44 | 0 | 11.56009792 | 0.00000000" in body
    for url in re.findall(r"\]\(([^)]+)\)", body):
        target = (link_report.REPORT.parent / url).resolve()
        assert target.is_relative_to(Path.cwd()) and target.is_file()


def test_resealed_cost_change_cannot_replace_the_pinned_report(release, monkeypatch, tmp_path):
    stage = "remainder"
    paths = link_stage.paths
    inputs, run, proposals, draw, votes, summary = paths(stage)

    def replace(path, data):
        new = tmp_path / path.name
        new.write_bytes(canonical(data) + b"\n")
        return new

    # Change the estimate and update every downstream public hash up to the package pin.
    stats = index_report.read_json(run)
    stats["cost"]["estimate"].update(confirmed_cny="1.00000000", upper_cny="1.00000000")
    run = replace(run, stats)
    draw = replace(draw, dict(index_report.read_json(draw), run=digest(run.read_bytes())))
    summary = replace(
        summary, dict(index_report.read_json(summary), draw=digest(draw.read_bytes()))
    )
    changed = inputs, run, proposals, draw, votes, summary
    monkeypatch.setattr(link_stage, "paths", lambda s: changed if s == stage else paths(s))
    monkeypatch.setattr(snapshot, "load", lambda: release)
    monkeypatch.setattr(link_report, "REPORT", tmp_path / "report.md")
    assert link_audit.public(stage, release.pack)[0]["counts"]["published"] == 545
    with pytest.raises(ValueError, match="pinned interaction bundle"):
        link_report.main(["--write"])
    assert not link_report.REPORT.exists()


def test_costs_exclude_duplicate_runs_and_preserve_the_hold():
    table, upper = link_report.charges(["remainder"])
    assert "| Full study | 2,502 | 1,592 | 4,094 | 90 | 1 | 21.16462176 | 0.03914800 |" in table
    assert str(upper) == "21.20376976"
    with pytest.raises(ValueError, match="Repeated interaction receipt"):
        link_report.charges(["remainder", "remainder"])


def test_check_is_read_only_and_byte_exact(tmp_path, monkeypatch):
    report = tmp_path / "report.md"
    monkeypatch.setattr(link_report, "REPORT", report)
    monkeypatch.setattr(link_report, "render", lambda: "Public report\n")
    report.write_bytes(b"Public report\r\n")
    with pytest.raises(ValueError, match="Stale"):
        link_report.main(["--check"])
    assert report.read_bytes() == b"Public report\r\n"
    link_report.main(["--write"])
    assert report.read_bytes() == b"Public report\n"
    link_report.main(["--check"])
    with pytest.raises(SystemExit):
        link_report.main(["--check", "--write"])


def test_empty_group_has_no_endorsement_rate():
    assert link_report.rate(0, 0) == "—"
    assert link_report.rate(0, 4) == "0/4 (0.0%)"
