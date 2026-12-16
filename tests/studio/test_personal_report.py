"""Exercise the offline personal gameplay report without source text or provider access."""

from collections import Counter
from unittest.mock import Mock
from xml.etree import ElementTree as ET

import pytest

from research.data_recovery import personal_report as report

FULL = (1, 1, 1, 1, 1)
CORE = (1, 1, 0, 1, 0)
NO = (0, 0, 0, 0, 0)


@pytest.fixture
def study(monkeypatch):
    # Controls contain two unanimous endorsements, a split and a joint negative.
    rows, votes = {}, {}
    for i in range(23):
        rows[i] = dict(
            verdict="supported" if i < 16 else "check-link",
            stratum="linked-cue" if i < 12 else "person",
        )
    votes.update(dict.fromkeys(range(12), (FULL, FULL)))
    votes.update(enumerate([(FULL, CORE), (CORE, FULL), (CORE, CORE), (NO, NO)], 12))
    votes.update(enumerate([(FULL, FULL), (FULL, FULL), (FULL, NO), (NO, NO)], 16))
    audit, selected = report.personal_audit.summarize(rows, votes)
    verified = Mock(return_value=(audit, selected))
    monkeypatch.setattr(report.personal_audit, "verified", verified)
    monkeypatch.setattr(report.personal_audit, "run", lambda *a: pytest.fail("Private replay"))
    monkeypatch.setattr(report.trial, "extract", lambda *a: pytest.fail("Unexpected extraction"))
    files = {}
    for i, wave in enumerate(report.trial.WAVES):
        seal, summary, *_ = report.trial.paths(wave)
        files[seal] = dict(
            selected=dict(count=30, games=18, languages={"english": 23, "schinese": 7}),
            retained=dict(count=43),
            strata={"linked-cue": 17, "person": 13},
        )
        linked = Counter(supported=12, skipped=3, incomplete=1, transport=1)
        person = Counter({"supported": 4, "check-link": 7, "invalid-check": 1, "anchors": 1})
        files[summary] = dict(
            count=30,
            outcomes=linked + person,
            strata={"linked-cue": linked, "person": person},
            incremental=dict(
                receipts=str(i) * 64,
                stages={"personal-draft": 30, "personal-check": 24},
                estimate=dict(
                    attempts=54,
                    non_stop=1,
                    confirmed_cny="0.11000002",
                    reserved_cny="0.03000001",
                    upper_cny="0.14000003",
                ),
            ),
        )
    monkeypatch.setattr(report.index_report, "read_json", files.__getitem__)
    return files, verified


def test_cumulative_report_separates_controls_and_pools_counts_before_intervals(study):
    _, verified = study
    text, chart = report.render(["coverage", "depth"])
    assert [c.args[0] for c in verified.call_args_list] == ["coverage", "depth"]
    assert "fully endorsed 24 of 32 model approvals" in text
    assert "60 first-person review passages (40.00% of passages)" in text
    assert text.count("| 43 | 30 | 18 | 23 | 7 | 17 | 13 |") == 2
    assert "| With connective | 34 | 6 | 2 | 0 | 2 | 0 | 24 |" in text
    assert "| Without connective | 26 | 0 | 2 | 2 | 0 | 14 | 8 |" in text
    assert "| All | Model approvals | 32/32 | 30 | 24 (75.0%) | 57.9%–86.7% | 4 | 4 |" in text
    assert "| All | Held controls | 8/14 | 4 | 4 (50.0%) | 21.5%–78.5% | 2 | 2 |" in text
    assert "| With connective | Held controls | — | 0 | — | — | 0 | 0 |" in text
    assert "| All | 60 | 48 | 108 | 2 | 2 | 0.22000004 | 0.06000002 |" in text
    assert "**0.28000006 CNY**" in text
    assert "personal_report coverage depth --check" in text
    assert "545 links" in text and "interaction-index.md" in text
    assert "published" not in text.lower() and ".cache" not in text

    root = ET.fromstring(chart)
    assert root.attrib["width"] == "960" and root.attrib["role"] == "img"
    title, desc = root.attrib["aria-labelledby"].split()
    assert root.find(f".//*[@id='{title}']").text
    description = root.find(f".//*[@id='{desc}']").text
    assert "32 model approvals, both AI readers fully endorsed 24" in description
    assert "8 graded controls, both endorsed 4" in description
    bars = root.findall(".//{*}rect[@height='24']")
    assert [float(r.attrib["width"]) for r in bars] == [243.75, 40.625, 40.625, 162.5, 81.25, 81.25]
    assert "href=" not in chart and "<script" not in chart


def test_zero_approvals_never_creates_a_rate_or_control(study):
    files, verified = study
    _, path, *_ = report.trial.paths("coverage")
    run = files[path]
    run["outcomes"] = Counter(skipped=30)
    run["strata"] = {"linked-cue": Counter(skipped=17), "person": Counter(skipped=13)}
    run["incremental"]["stages"] = {"personal-draft": 30}
    run["incremental"]["estimate"].update(
        attempts=30, non_stop=0, reserved_cny="0", upper_cny="0.11000002"
    )
    verified.return_value = report.personal_audit.summarize({}, {})
    text, chart = report.render(["coverage"])
    assert "fell short of the threshold" in text
    assert "| Model approvals | — | 0 | — | — | 0 | 0 |" in text
    assert chart.count("No grades") == 2
    assert 'height="24"' not in chart


@pytest.mark.parametrize("waves", [[], ["depth"], ["coverage", "tail"], ["coverage", "coverage"]])
def test_ranges_must_be_a_nonempty_prefix(waves):
    with pytest.raises(ValueError, match="consecutive"):
        report.render(waves)


@pytest.mark.parametrize("value", ["Infinity", "-Infinity", "NaN", "-1"])
def test_nonfinite_or_negative_amounts_do_not_enter_a_chart(study, value):
    files, _ = study
    _, path, *_ = report.trial.paths("coverage")
    files[path]["incremental"]["estimate"].update(confirmed_cny=value, upper_cny=value)
    with pytest.raises(ValueError, match="cost"):
        report.render(["coverage"])


def test_duplicate_receipts_and_ungraded_approvals_fail_closed(study):
    files, verified = study
    _, path, *_ = report.trial.paths("depth")
    files[path]["incremental"]["receipts"] = "0" * 64
    with pytest.raises(ValueError, match="Repeated"):
        report.render(["coverage", "depth"])
    verified.return_value[0]["groups"].pop("pass")
    with pytest.raises(ValueError, match="grades"):
        report.render(["coverage"])


def test_cli_compares_both_artifacts_byte_for_byte(study, monkeypatch):
    paths = [Mock(), Mock()]
    for name, path in zip(("REPORT", "CHART"), paths, strict=True):
        monkeypatch.setattr(report, name, path)
        path.write_bytes.side_effect = lambda data, p=path: setattr(
            p.read_bytes, "return_value", data
        )
    args = list(report.trial.WAVES)
    report.main([*args, "--write"])
    report.main(["--check", *args])
    assert b"coverage depth tail earlier --check" in paths[0].read_bytes()
    paths[1].read_bytes.return_value += b"\n"
    with pytest.raises(ValueError, match="Stale"):
        report.main([*args, "--check"])
    for path in paths:
        path.write_bytes.assert_called_once()
    with pytest.raises(SystemExit):
        report.main([*args, "--write", "--check"])
    with pytest.raises(SystemExit):
        report.main(["--check"])
