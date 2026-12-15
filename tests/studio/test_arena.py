"""Guard the comparison against mismatched inputs, fake tool use and unsafe navigation."""

import asyncio
import json
from copy import deepcopy

import httpx
import pytest

from scripts.studio import arena_site, serve
from scripts.studio.arena_preview import Request
from scripts.studio.arena_site import RESULTS, audit, calls, read, verified_assets


def test_discovery_and_failed_requests_are_not_treatment():
    discover = {"kind": "mcpToolCall", "server": "codex", "tool": "list_mcp_resources"}
    service = {
        "kind": "mcpToolCall",
        "server": "funatlas",
        "tool": "compare_openings",
        "status": "failed",
        "error": False,
    }
    assert calls([discover], False) == []
    with pytest.raises(ValueError, match="Access alone"):
        calls([discover, service], True)
    success = dict(service, status="completed")
    assert calls([discover, service, success], True) == ["compare_openings"]
    with pytest.raises(ValueError, match="Unexpected tool"):
        calls([success], False)
    with pytest.raises(ValueError, match="Unexpected tool"):
        calls([dict(success, server="elsewhere")], True)


def test_bounded_shared_preview():
    assert Request(width=390, height=790).seed == 733
    for override in [{"path": "/"}, {"width": 5000}, {"seed": -1}, {"actions": ["x"] * 161}]:
        with pytest.raises(ValueError):
            Request.model_validate({"width": 390, "height": 790} | override)


def test_switcher_contains_two_opaque_frames_and_safe_payload():
    art = {"assets/scene.png": "data:image/png;base64,AA=="}
    injected = '<script>throw Error("escaped")</script>'
    game = {"html": '<img src="assets/scene.png">' + injected, "sha256": "a"}
    html = arena_site.render(art, [game, dict(game, sha256="b")])
    assert injected not in html
    assert html.count('sandbox="allow-scripts"') == 2
    assert "allow-same-origin" not in html
    assert "connect-src 'none'" in html and "script-src 'sha256-" in html
    encoded = html.split('<script type="application/json" id="pair">')[1].split("</script>")[0]
    assert json.loads(encoded)["games"][0]["html"] == game["html"]


def test_local_http_policy(monkeypatch):
    monkeypatch.setattr(arena_site, "page", lambda: "Wispwood")
    monkeypatch.setattr(serve.portable, "tidepost", lambda: "reference")
    monkeypatch.setattr(serve.portable, "atlas", lambda: "guide")

    async def exercise():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=serve.service()),
            base_url="http://127.0.0.1:8866",
        ) as client:
            response = await client.get("/")
            assert response.status_code == 200 and response.text == "Wispwood"
            assert response.headers["content-encoding"] == "gzip"
            assert response.headers["x-frame-options"] == "DENY"
            assert "no-store" in response.headers["cache-control"]
            assert (await client.head("/", headers={"Host": "localhost:45882"})).status_code == 200
            assert (await client.post("/")).status_code == 404
            for path in ["/?hint=1", "/report", "/.git/config", "/assets/scene.png"]:
                assert (await client.get(path)).status_code == 404
            for headers in [
                {"host": "untrusted.example"},
                {"host": "localhost.untrusted.example"},
                {"origin": "http://untrusted.example"},
                {"sec-fetch-site": "cross-site"},
                {"sec-fetch-site": "same-site"},
            ]:
                assert (await client.get("/", headers=headers)).status_code == 404

    asyncio.run(exercise())


def test_frozen_pair_is_independent_and_verifiable():
    art, games = audit(RESULTS)
    assert len(art) == 3
    assert len({game["sha256"] for game in games}) == 2
    assert sorted(game["used"] for game in games) == [False, True]
    assert all(g["used"] == bool(g["successes"]) for g in games)
    original = read(RESULTS / "protocol.json")
    for field in ["input_sha256", "instruction_sha256", "assets"]:
        changed = deepcopy(original)
        if field == "assets":
            changed[field][0]["sha256"] = "0" * 64
        else:
            changed[field] = "0" * 64
        with pytest.raises(ValueError):
            verified_assets(changed)


def test_pilot_preserves_interruption_and_gameplay_evidence():
    from scripts.studio.arena_pilot import PILOT, checked
    from scripts.studio.arena_site import SLOTS

    meta = read(PILOT / "verification.json")
    assert meta["status"] == "interrupted"
    assert "Vote &amp; reveal" in checked()
    assert read(PILOT / "loopback.json")["passed"]
    for name in SLOTS:
        folder = PILOT / name
        assert not (folder / "receipt.json").exists()
        check = read(folder / "browser.json")
        assert check["walks"]["seeds"] == 128
        assert {item["input"] for item in check["routes"]} == {"mouse", "keyboard", "touch"}
        assert len(read(folder / "controls.json")["scenarios"]) == 3
        assert all(
            c["topmost"] and c["inView"]
            for viewport in check["viewports"]
            for c in viewport["controls"]
        )
        assert (
            read(folder / "openings.json")["sequences"] == read(folder / "engine.json")["branches"]
        )


def test_replay_records_include_successes_and_failures():
    from scripts.studio.arena_evidence import observed
    from scripts.studio.arena_pilot import PILOT
    from scripts.studio.host import digest

    for pair in [PILOT, RESULTS]:
        events = observed(pair)
        report = read(pair / "replay.json")
        assert report["model_turns"] == 0
        assert report["requests"] == len(events)
        assert report["successful"] == report["identical_successes"] > 0
        for event, call in zip(events, report["calls"], strict=True):
            assert event["tool"] == call["tool"]
            assert event["reply_sha256"] == call["reply_sha256"]
            assert digest(event["arguments"]) == call["args_sha256"]
            assert call["success"] == (event["status"] == "completed" and not event["error"])
            if call["success"]:
                assert call["identical"]
                assert call["replay_sha256"] == call["reply_sha256"]
    pilot = read(PILOT / "replay.json")
    assert pilot["requests"] - pilot["successful"] == 1


def test_attempts_have_distinct_contexts_and_identical_frames():
    rows = read(RESULTS / "attempts.json")
    assert len({r["input_sha256"] for r in rows}) == 1
    assert len({key for r in rows for key in r["thread_sha256"]}) == 2 * len(rows)
    assert all(row["game_files_at_stop"] == [[], []] for row in rows[:2])
