"""Keep the vote, original artifacts and post-vote evidence verifiable and separate."""

import asyncio
import gzip
import json
import sqlite3
import subprocess
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from copy import deepcopy
from pathlib import Path

import httpx
import pytest

from scripts.studio import arena_exchange, arena_pilot, arena_site, serve
from scripts.studio.arena_feedback import Ballot, Inbox, from_export, result_for


def payload(html):
    return json.loads(
        html.split('<script type="application/json" id="pair">')[1].split("</script>")[0]
    )


def test_legacy_energy_patch_needs_no_writable_checkout(monkeypatch):
    run = subprocess.run
    scratch = []

    def observe(command, **kwargs):
        work = Path(kwargs["cwd"])
        assert work.is_dir() and work != Path.cwd()
        assert work.stat().st_mode & 0o077 == 0
        scratch.append(work)
        return run(command, **kwargs)

    monkeypatch.setattr(subprocess, "run", observe)
    builds = [{}, {}]
    arena_pilot.update_energy(builds)
    assert len(scratch) == 1 and not scratch[0].exists()
    assert "energyChange" in builds[1]["html"]


def test_studio_loads_shared_images_once_and_keeps_offline_html_portable(edition):
    page, _ = arena_pilot.playtest(online=True, studio=True)
    data = payload(page)
    assets = list(arena_site.web_art())
    assert data["art"] == {name: url for name, url, _ in assets}
    assert len(gzip.compress(page.encode(), compresslevel=3)) < 150_000
    assert sum(len(image) for _, _, image in assets) < 1_500_000
    original, _ = edition
    assert data["id"] == original["id"]
    assert data["games"] == original["games"]
    assert all(url.startswith("data:image/png;base64,") for url in original["art"].values())


@pytest.fixture(scope="module")
def edition():
    page, catalog = arena_pilot.playtest()
    assert "connect-src 'none'" in page
    return payload(page), catalog


@pytest.fixture
def vote(edition):
    data, _ = edition
    return Ballot(
        submission="a" * 32,
        pair=data["id"],
        assignment=1,
        choice="A",
        notes="I liked the opening hand.",
    )


def test_wisp_update_preserves_the_experiment_and_rules(edition):
    data, catalog = edition
    original = payload(arena_pilot.checked())
    assert set(catalog) == {original["id"], data["id"]}
    assert data["id"] != original["id"] == data["review"]["originalId"]
    assert data["games"][0] == original["games"][0]
    old, new = (d["games"][1]["html"] for d in (original, data))

    def rules(game):
        return game.split('<script id="rules">')[1].split("</script>")[0]

    assert "energyChange" not in old and "energyChange" in new
    assert rules(old) == rules(new)
    assert arena_site.sha(new.encode()) == data["games"][1]["sha256"]
    assert "snapshot" not in data["review"]


@pytest.mark.parametrize("repeat,counts", [(False, [0, 7]), (True, [8, 0])])
def test_exchanges_match_original_tools_and_responses(edition, repeat, counts):
    data = payload(arena_pilot.playtest(repeat=True)[0]) if repeat else edition[0]
    review = data["review"]
    assert review["prompt"] == (arena_site.BASE / "brief.txt").read_text()
    assert [len(s["calls"]) for s in review["sides"]] == counts
    assert len({s["messageHash"] for s in review["sides"]}) == 1
    assert list(review["assets"]) == ["assets/" + name for name in arena_site.ART]
    for game, side in zip(data["games"], review["sides"], strict=True):
        assert side["checkpoint"]["preview"] in side["previews"]
        assert sum(r["success"] for r in side["calls"]) == game["successes"]
    if not repeat:
        calls = review["sides"][1]["calls"]
        assert calls[1]["samePlanAs"] == 1
        assert not calls[5]["success"] and calls[6]["success"]
        assert calls[6]["reply"]["structuredContent"]["first_invalid"]["shortfall"] == 1
        assert not any("wisp" in json.dumps(c["arguments"]).lower() for c in calls)


def test_changed_response_never_appears_as_a_verified_exchange(monkeypatch, tmp_path):
    bad = tmp_path / "bad.json"
    pair = arena_pilot.PILOT
    replies = arena_site.read(arena_exchange.archive(pair))
    replies[0]["structuredContent"]["plan"]["rival"] = "Changed."
    bad.write_text(json.dumps(replies))
    monkeypatch.setattr(arena_exchange, "archive", lambda _: bad)
    with pytest.raises(ValueError, match="Changed response"):
        arena_exchange.transcript(pair)


def test_private_copy_keeps_original_assignment_and_never_enters_the_public_build(edition, vote):
    data, catalog = edition
    note = "</script><script>throw Error('example')</script>"
    old = vote.model_copy(update={"pair": data["review"]["originalId"], "notes": note})
    result = result_for(old, catalog)
    page, _ = arena_pilot.playtest(result=result)
    assert "connect-src 'none'" in page and note not in page
    assert payload(page)["review"]["snapshot"] == {
        "pair": old.pair,
        "assignment": old.assignment,
        "vote": {"choice": old.choice, "notes": note},
    }
    with pytest.raises(ValueError, match="offline"):
        arena_pilot.playtest(result=result, online=True)
    altered = deepcopy(result)
    altered["builds"]["B"]["successfulCalls"] += 1
    with pytest.raises(ValueError):
        from_export(altered, catalog)


def stored(path):
    with closing(sqlite3.connect(path)) as db:
        return [(s, json.loads(v)) for s, v in db.execute("SELECT source, result FROM votes")]


def test_receipts_are_idempotent_and_reject_overwrites(tmp_path, edition, vote):
    _, catalog = edition
    path = tmp_path / "private" / "votes.sqlite3"
    inbox = Inbox(path, catalog)
    with ThreadPoolExecutor(max_workers=4) as executor:
        receipts = set(executor.map(inbox.save, [vote] * 8))
    assert len(receipts) == 1
    assert Inbox(path, catalog).save(vote) in receipts
    with pytest.raises(ValueError, match="already used"):
        inbox.save(vote.model_copy(update={"choice": "B"}))
    assert stored(path) == [("browser", result_for(vote, catalog))]
    assert path.stat().st_mode & 0o077 == 0
    assert path.parent.stat().st_mode & 0o077 == 0


def test_original_import_can_be_verified_once_from_its_tab(tmp_path, edition, vote):
    data, catalog = edition
    inbox = Inbox(tmp_path / "votes.sqlite3", catalog)
    old = vote.model_copy(update={"pair": data["review"]["originalId"]})
    result = result_for(old, catalog)
    receipt = inbox.save(from_export(result, catalog), source="chat")
    assert inbox.save(old) == receipt
    assert stored(inbox.path) == [("chat", result)]
    # An identical preference on a different build is a separate observation.
    assert inbox.save(vote) != receipt
    assert len(stored(inbox.path)) == 2


def test_only_live_mode_accepts_bounded_same_origin_submissions(
    tmp_path, edition, vote, monkeypatch
):
    _, catalog = edition
    db = tmp_path / "votes.sqlite3"
    origin = "http://localhost:41997"
    monkeypatch.setattr(arena_pilot, "playtest", lambda *, online: ("comparison", catalog))
    monkeypatch.setattr(serve.portable, "atlas", lambda: "offline")
    monkeypatch.setattr(serve.portable, "tidepost", lambda: "offline")

    async def exercise():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=serve.service(playtest=True, database=db)),
            base_url=origin,
        ) as client:
            page = await client.get("/")
            assert "connect-src 'self'" in page.headers["content-security-policy"]
            old = await client.get("/Tidepost.html")
            assert "connect-src 'none'" in old.headers["content-security-policy"]
            assert (await client.get("/feedback")).status_code == 404
            body = vote.model_dump()
            allowed = {"origin": origin}
            for headers in [
                {},
                {"origin": "null"},
                {"origin": "http://127.0.0.1:41997"},
                {"origin": origin, "sec-fetch-site": "cross-site"},
                {"origin": "http://other.example", "host": "other.example"},
            ]:
                assert (
                    await client.post("/feedback", json=body, headers=headers)
                ).status_code == 404
            for bad in [
                {"pair": "0" * 64},
                {"assignment": True},
                {"assignment": 2},
                {"choice": "win"},
                {"source": "chat"},
                {"notes": "x" * 801},
                {"successfulCalls": 900},
            ]:
                assert (
                    await client.post("/feedback", json=body | bad, headers=allowed)
                ).status_code == 400
            wrong = await client.post("/feedback", headers=allowed, content="{}")
            assert wrong.status_code == 415
            huge = await client.post("/feedback", headers=allowed, json={"notes": "x" * 8193})
            assert huge.status_code == 413
            assert stored(db) == []
            one = await client.post("/feedback", json=body, headers=allowed)
            two = await client.post("/feedback", json=body, headers=allowed)
            assert one.status_code == two.status_code == 200
            assert one.json() == two.json()
            assert set(one.json()) == {"receipt"}
            assert stored(db) == [("browser", result_for(vote, catalog))]

    asyncio.run(exercise())
