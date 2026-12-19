"""Replay the maker evidence with no provider keys. Treat even local game text as untrusted."""

import json
from hashlib import sha256

import pytest

from research.companion.maker import evidence
from research.companion.meter import HERE, read
from research.companion.reading import panel, score
from scripts.companion import playtest
from scripts.companion.report import feedback


def demo():
    record = read(HERE / "recovery-browser.json")[1]["report"]
    return dict(observed=record, interpretation=feedback(record), possible_analogies=[])


def test_verified_public_messages_and_tools_are_bound_to_the_game():
    packet = evidence.load()
    pair = packet["slots"]
    assert len(evidence.calls(pair["slot-2"])) == 15
    assert evidence.calls(pair["slot-1"]) == []
    saved = pair["slot-2"]["responses"][0]["structuredContent"]
    saved["revision"] = "rewritten"
    with pytest.raises(ValueError, match="digest"):
        evidence.verify_pair(packet)
    original = evidence.load()
    original["slots"]["slot-1"]["phases"]["draft"]["rules"] += " "
    with pytest.raises(ValueError, match="asset"):
        evidence.verify_pair(original)


def test_public_rating_sample_contains_every_disagreement():
    rows = panel()
    assert len(rows) == 53
    assert score(rows) == read(HERE / "reading.json")


def test_internal_page_is_static_and_escapes_untrusted_html(tmp_path):
    obj = demo()
    text = '<script>window.alert("private")</script>'
    obj["observed"]["recovery"]["winning_buttons"][0] = text
    obj["possible_analogies"] = [dict(key=text, game=text, statement=text, limit=text)]
    out = playtest.files(obj)
    assert set(out) == {"index.html", "report.json", "CHECKSUMS.sha256"}
    assert json.loads(out["report.json"]) == obj
    page = out["index.html"].decode()
    assert text not in page and page.count("&lt;script&gt;") == 5
    assert "default-src 'none'" in page and "unsafe-inline" not in page
    assert 'class="focus"' in page and "all 1 " not in page
    for f in ["index.html", "report.json"]:
        assert sha256(out[f]).hexdigest().encode() in out["CHECKSUMS.sha256"]
    target = tmp_path / "report"
    playtest.publish(target, out)
    playtest.publish(target, out, check=True)
    (target / "index.html").write_text("damaged")
    with pytest.raises(ValueError, match="mismatch"):
        playtest.publish(target, out, check=True)


def test_page_handles_withdrawal_unknowns_faults_and_retests():
    doc = demo()
    o = doc["observed"]
    o.update(
        first_loss={"status": "unresolved", "actions": ["one"]},
        issue_counts={"meter_mismatch": 1},
        examples=[
            dict(after=["one"], kind="meter_mismatch", item="Fuel", expected="1", observed="0")
        ],
    )
    o["retest"] = dict(
        previous="test",
        routes=[dict(actions=["one"], before="won", after="lost", comparison="outcome changed")],
        limit="Only the original choices were tested.",
    )
    report = playtest.render(doc)
    assert "more runs" in report and "Fuel" in report and "outcome changed" in report
    o.update(status="withdrawn", error="unexpected_window", reproduce=["one"])
    del o["retest"], o["routes"]
    doc["interpretation"] = feedback(o)
    page = playtest.render(doc)
    assert (
        "Report withdrawn" in page
        and "unexpected_window" in page
        and "One possible explanation" in page
    )
    assert "Routes" not in page and "Fuel" not in page


def test_report_cli_refuses_ambiguous_targets_and_never_overwrites(tmp_path, monkeypatch):
    for args in (
        ["--example", "--compare-to", "a" * 64],
        ["--example", "--game", str(tmp_path)],
        ["--example"],
    ):
        monkeypatch.setattr("sys.argv", ["playtest", *args, "--out", str(tmp_path)])
        with pytest.raises(SystemExit) as err:
            playtest.main()
        assert err.value.code == 2
    assert not list(tmp_path.iterdir())


def test_recorded_exchange_rejects_unbound_receipts():
    from research.companion.example import recorded

    receipts = read(HERE / "example-receipts.json")
    original = read(HERE / "example.json")
    assert recorded(receipts) == original
    key = original["first"]["writer"]["usage"]["request"]
    receipts[key]["input_sha256"] = "f" * 64
    with pytest.raises(ValueError, match="Invalid receipt"):
        recorded(receipts)
