"""Check the archived Sky Post studies without new maker, browser or model runs."""

import json
import re

import pytest

from scripts.studio.arena_site import SLOTS, read
from scripts.studio.host import digest
from scripts.studio.trial4.domain import INPUT, PAIRS, REPORTS
from scripts.studio.trial4.release import verify_release


def test_preflight_matches_the_four_real_makers():
    probe = read(REPORTS / "preflight.json")
    assert probe["edition"] == "v04"
    assert probe["makerTurns"] == probe["dailyAllowanceCNY"] == 0
    assert probe["isolatedShell"] and probe["independentThreads"] and probe["canaryRead"]
    protocols = [read(INPUT / name / "protocol.json") for name in PAIRS]
    assert len({p["edition"] for p in protocols}) == 1
    assert probe["revisionFiles"] == digest(protocols[1]["materials"])
    for p in protocols:
        assert p["common"] == probe["common"] and p["created"] > probe["observed"]
        assert sorted((a["tools"] for a in p["arms"]), key=len) == probe["tools"]


def test_verified_release_binds_review_requests_and_browser_results():
    release = verify_release()
    assert set(release["studies"]) == set(PAIRS)
    for study in release["studies"].values():
        own, linked = sorted(study["makers"], key=lambda m: m["connected"])
        assert not own["calls"] and not own["unsuccessful"]
        assert "playtest" not in own["draft"] and "playtest" in linked["draft"]
        assert own["final"]["playtest"]["replayed"] == linked["final"]["playtest"]["replayed"] == 6
        turns = linked["consultationResults"]
        assert len(turns) == linked["calls"]["consult_design"]
        assert any(t["pass"] == "draft" and t["alsoInspected"] for t in turns)
        assert any(t["pass"] == "final" for t in turns)
        for arm in study["makers"]:
            assert arm["draft"]["previews"] and arm["final"]["previews"]
    assert len({r["offlineSHA"] for r in release["browsers"].values()}) == 1


@pytest.mark.parametrize(
    ("pair", "connected", "buttons", "expected"),
    [
        ("creation", True, "222222", (17, 24)),
        ("creation", True, "222211", (22, 22)),
        ("creation", False, "131323", (20, 27)),
        ("revision", True, "111312", (21, 22)),
        ("revision", False, "311313", (21, 22)),
    ],
)
def test_maker_replays_in_field_notes(pair, connected, buttons, expected):
    protocol = read(INPUT / pair / "protocol.json")
    index = next(i for i, arm in enumerate(protocol["arms"]) if bool(arm["tools"]) == connected)
    folder = INPUT / pair / SLOTS[index]
    public = (folder / "final/summary.md").read_text()
    assert buttons in "".join(re.findall(r"pick([1-3])", public))
    path = "".join(str(int(i) - 1) for i in buttons)
    actual = tuple(
        read(folder / phase / "chart.json")["skies"]["733"][path]["km"]
        for phase in ("draft", "final")
    )
    assert actual == expected


def test_reader_annotations_apply_only_to_observed_replies():
    annotations = read(INPUT / "annotations.json")
    observed = set()
    for pair in PAIRS:
        for slot in SLOTS:
            root = INPUT / pair / slot
            rows = [
                json.loads(line) for line in (root / "final/events.jsonl").read_text().splitlines()
            ]
            calls = [r for r in rows if r.get("server") == "funatlas"]
            for row in calls:
                key = row["reply_sha256"]
                if row["status"] != "completed":
                    assert key in annotations
                observed.add(key)
    assert set(annotations) <= observed
    assert all(item["title"] and item["note"] for item in annotations.values())
