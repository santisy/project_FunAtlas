"""Check local readiness without calling a provider or exposing operator details."""

import asyncio
import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from mcp import Client

from funatlas.studio import desk, readiness
from funatlas.studio.design_mcp import server
from funatlas.studio.design_model import DesignModel, committed_today
from funatlas.studio.readiness import consultation_status, diagnose


def test_old_and_new_ledgers_have_the_same_headroom_without_a_write(tmp_path):
    path = tmp_path / "archive.sqlite3"
    assert committed_today(path) == 0 and not path.exists()
    now = datetime.now(UTC)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE requests (utc TEXT, amount INTEGER)")
        db.executemany(
            "INSERT INTO requests VALUES (?, ?)",
            [((now - timedelta(days=1)).isoformat(), 3), (now.isoformat(), 7)],
        )
    before = path.read_bytes()
    assert committed_today(path) == 7
    assert path.read_bytes() == before
    DesignModel(None, path, daily_limit=1000)
    assert committed_today(path) == 7
    link = tmp_path / "link"
    link.symlink_to(path)
    with pytest.raises(ValueError, match="private"):
        committed_today(link)


def test_doctor_does_not_contact_a_provider_or_claim_access(tmp_path, monkeypatch):
    lib = SimpleNamespace(
        pack=SimpleNamespace(revision="dataset", catalog={}), edition="index", encoder=None
    )
    path = tmp_path / "unused.sqlite3"
    monkeypatch.setenv("FUNATLAS_DAILY_CNY", "1.30")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "  ")
    report = diagnose(lib, "v04", path)
    assert report["consultation"] == "missing_key"
    assert not report["provider_key_present"]
    assert report["remaining_at_peak_cny"] == 1.3
    monkeypatch.setenv("DEEPSEEK_API_KEY", "hidden-value")
    report = diagnose(lib, "v04", path)
    assert report["consultation"] == "configured_unverified"
    assert not report["provider_requests"] and not report["mcp_session_started"]
    assert "hidden-value" not in json.dumps(report) and not path.exists()
    assert diagnose(lib, "v02", path)["consultation"] == "pilot"
    monkeypatch.setenv("FUNATLAS_DAILY_CNY", "0")
    assert diagnose(lib, "v04", path)["consultation"] == "daily_limit"
    monkeypatch.setenv("FUNATLAS_DAILY_CNY", "invalid")
    assert diagnose(lib, "v04", path)["consultation"] == "meter_error"


def test_readiness_handles_meter_failure_without_disclosing_paths(tmp_path, monkeypatch):
    model = DesignModel(None, tmp_path / "meter", daily_limit=1)
    assert consultation_status(model) == "configured"

    def unreadable(*args):
        raise sqlite3.Error("private details")

    monkeypatch.setattr(readiness, "committed_today", unreadable)
    assert consultation_status(model) == "meter_error"
    assert consultation_status(None) == "off"


@pytest.mark.db
def test_exhaustion_visible_at_mcp_and_studio_start_with_search_available(library, tmp_path):
    model = DesignModel(None, tmp_path / "private.db", daily_limit=0)
    overview = desk.dispatch(library, model, "overview", {})
    assert overview["consultation"] == "daily_limit" and not overview["available"]
    assert "cny" not in json.dumps(overview).lower()

    async def check():
        async with Client(server(library, model)) as client:
            assert "daily Flash limit" in client.instructions
            result = await client.call_tool("browse_games", {"filters": {"limit": 1}})
            assert not result.is_error and result.structured_content["total"] > 0

    asyncio.run(check())
    assert committed_today(model.path) == 0
