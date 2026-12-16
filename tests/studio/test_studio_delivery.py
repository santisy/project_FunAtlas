"""The loopback viewer remains usable while slow design calls occupy both slots."""

import asyncio
import threading

import httpx

from scripts.studio import workbench


def test_search_timeout_returns_safe_retry_and_keeps_home_available(tmp_path, monkeypatch):
    from psycopg.errors import QueryCanceled

    def cancel(*args):
        raise QueryCanceled("private query details")

    monkeypatch.setattr(workbench, "playtest", lambda **_: ("<html>Local game</html>", {}))
    monkeypatch.setattr(workbench, "dispatch", cancel)
    app = workbench.service(None, None, database=tmp_path / "inbox.db")

    async def exercise():
        base = "http://127.0.0.1:8866"
        headers = {"origin": base, "x-funatlas": "studio"}
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url=base
        ) as client:
            error = await client.post("/api/search", headers=headers, json={"query": "card"})
            assert error.status_code == 503
            assert "timed out" in error.json()["error"] and "private" not in error.text
            assert (await client.get("/")).status_code == 200

    asyncio.run(exercise())


def test_busy_designer_does_not_block_the_game(tmp_path, monkeypatch):
    monkeypatch.setattr(workbench, "playtest", lambda **_: ("<html>Local game</html>", {}))
    app = workbench.service(None, None, database=tmp_path / "inbox.db")
    release = threading.Event()

    async def exercise():
        started = asyncio.Queue()
        loop = asyncio.get_running_loop()

        def wait_for_response(lib, model, name, data):
            assert name == "consult"
            loop.call_soon_threadsafe(started.put_nowait, data["question"])
            assert release.wait(8)
            return {"ok": True}

        monkeypatch.setattr(workbench, "dispatch", wait_for_response)
        base = "http://127.0.0.1:8866"
        headers = {"origin": base, "x-funatlas": "studio"}
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url=base
        ) as client:

            async def ask(label):
                return await client.post("/api/consult", headers=headers, json={"question": label})

            tasks = [asyncio.create_task(ask(name)) for name in ("first", "second")]
            try:
                async with asyncio.timeout(4):
                    assert {await started.get(), await started.get()} == {"first", "second"}
                    assert (await ask("extra")).status_code == 429
                    head, game, studio = await asyncio.gather(
                        client.head("/"), client.get("/"), client.get("/studio")
                    )
                    assert head.status_code == game.status_code == studio.status_code == 200
                    assert (
                        not head.content
                        and head.headers["content-length"] == game.headers["content-length"]
                    )
                    assert game.headers["content-encoding"] == "gzip"
                    assert "Local game" in game.text
                    assert not any(task.done() for task in tasks)
            finally:
                release.set()
                responses = await asyncio.gather(*tasks)
            assert all(r.status_code == 200 and r.json()["ok"] for r in responses)
            assert (await ask("afterward")).status_code == 200

    asyncio.run(exercise())


def test_delivery_checks_bind_each_visit_and_all_artwork():
    from hashlib import sha256

    import pytest

    from scripts.studio.trial4.delivery import PROFILES, verify

    online = "New paired page. " * 100
    page, files = workbench.sky_files(online)

    def sample(warm):
        return {
            "bodySHA256": sha256(page).hexdigest(),
            "decodedBytes": len(page),
            "domMs": 120,
            "loadMs": 300,
            "guideMs": 350,
            "firstClickMs": 40,
            "htmlBytes": 300,
            "rootTransferred": 600,
            "assets": [
                dict(path=p.decode(), transferred=0 if warm else len(b) + 300, bytes=len(b))
                for p, b in files.values()
            ],
        }

    runs = [
        dict(profile=p, samples=[dict(cold=sample(False), warm=sample(True)) for _ in range(3)])
        for p in PROFILES
    ]
    report = dict(engine="chromium", version="test", repetitions=3, runs=runs)
    assert verify(report, online)[0]["cold"]["guideMs"] == 350
    with pytest.raises(ValueError, match="Changed page"):
        verify(report, online + "changed")
    runs[1]["samples"][0]["warm"]["assets"][0]["transferred"] = 100
    with pytest.raises(ValueError, match="cache behavior"):
        verify(report, online)
