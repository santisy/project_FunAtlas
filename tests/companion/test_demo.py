"""Local end-to-end comparison. Never touch the owner's ballot box."""

from __future__ import annotations

import json
import os
import subprocess
import threading
from http.client import HTTPConnection
from pathlib import Path

import pytest

from scripts.companion.demo.build import render
from scripts.companion.demo.host import HOST, Box, Local


@pytest.fixture(scope="module")
def page():
    return render(online=True)


@pytest.fixture
def live(tmp_path, page):
    with Local(page, Box(tmp_path / "private"), 0) as httpd:
        thread = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.05})
        thread.start()
        try:
            yield httpd
        finally:
            httpd.shutdown()
            thread.join()


def ballot(live):
    return dict(
        id="a" * 32,
        pair=live.page.pair,
        a_slot=1,
        choice="B",
        notes="I needed the preview.",
        plays={"A": ["poppy", "bell", "bell"], "B": ["bell"] * 3},
    )


def call(live, method="GET", path="/", body=b"", **headers):
    conn = HTTPConnection(HOST, live.server_port, timeout=4)
    defaults = {
        "Origin": f"http://{HOST}:{live.server_port}",
        "Content-Type": "application/json",
        "X-FunAtlas-Vote": "1",
    }
    try:
        conn.request(method, path, body=body, headers={**defaults, **headers})
        res = conn.getresponse()
        return res.status, res.headers, res.read()
    finally:
        conn.close()


def send(live, obj, **headers):
    data = obj if isinstance(obj, bytes) else json.dumps(obj).encode()
    return call(live, "POST", "/ballots", data, **headers)


def test_only_the_home_page_is_readable(live):
    status, headers, html = call(live)
    assert status == 200 and html == live.page.html
    assert live.server_address[0] == "127.0.0.1"
    assert "frame-ancestors 'none'" in headers["Content-Security-Policy"]
    assert headers["Cache-Control"] == "no-store"
    assert "Access-Control-Allow-Origin" not in headers
    assert call(live, "HEAD")[2] == b""
    for route in ("/ballots", "/votes", "/raw", "/index.html", "/?debug=true", "/../README.md"):
        assert call(live, path=route)[0] == 404
    assert call(live, Host="somewhere.invalid")[0] == 403
    assert call(live, Origin="https://somewhere.invalid")[0] == 403


def test_exactly_once_submissions_and_no_readback(live):
    item = ballot(live)
    for _ in range(2):
        status, _, body = send(live, item)
        assert status == 200 and json.loads(body) == {"id": item["id"]}
    assert send(live, {**item, "choice": "A"})[0] == 409
    assert send(live, {**item, "pair": "1" * 64})[0] == 412
    assert call(live, path="/ballots")[0] == 404
    assert live.box.path.stat().st_mode & 0o777 == 0o600
    (saved,) = list(Box(live.box.path.parent).entries())
    assert saved.pop("utc")
    assert saved == dict(with_funatlas="B", **item)


def test_require_same_origin_and_valid_votes(live):
    item = ballot(live)
    for overrides in (
        {"Origin": "null"},
        {"Sec-Fetch-Site": "cross-site"},
        {"X-FunAtlas-Vote": "0"},
        {"Host": "wrong.invalid"},
        {"Origin": "http://127.0.0.1:1111"},
    ):
        assert send(live, item, **overrides)[0] == 403
    assert send(live, item, **{"Content-Type": "text/plain"})[0] == 415
    assert send(live, b" " * 9000)[0] == 413
    for extra in (
        dict(choice="x"),
        dict(plays={"A": ["poppy"]}),
        dict(unexpected=True),
        dict(plays={**item["plays"], "A": ["daisy", "wild", "poppy"]}),
        dict(a_slot=True),
        dict(notes="x" * 1001),
        dict(id="short"),
        dict(notes="\ud800"),
    ):
        assert send(live, {**item, **extra})[0] == 400
    for row in (b"\x80", b"{", b'{"id":5,' + json.dumps(item).encode()[1:]):
        assert send(live, row)[0] == 400
    assert not list(live.box.entries())


def test_fail_closed_on_exposed_or_linked_storage(tmp_path):
    folder = tmp_path / "bad"
    folder.mkdir()
    folder.chmod(0o750)
    with pytest.raises(ValueError, match="owner"):
        Box(folder)
    folder.chmod(0o700)
    link = tmp_path / "link"
    link.symlink_to(folder)
    with pytest.raises(ValueError, match="owner"):
        Box(link)
    (folder / "honey-hop.sqlite3").symlink_to(tmp_path / "other")
    with pytest.raises(OSError):
        Box(folder)
    assert not (tmp_path / "other").exists()


@pytest.mark.skipif(
    os.getenv("FUNATLAS_BROWSER_TESTS") != "1", reason="Requires Node and Chromium."
)
def test_play_actual_page_both_assignments_and_dropped_receipt(live, tmp_path):
    file = tmp_path / "offline.html"
    offline = render()
    assert offline.pair == live.page.pair and "connect-src 'none'" in offline.policy
    file.write_bytes(offline.html)
    final = subprocess.run(
        [
            "node",
            str(Path(__file__).with_name("demo.cjs")),
            f"http://{HOST}:{live.server_port}/",
            file.as_uri(),
        ],
        check=True,
        capture_output=True,
        timeout=100,
        text=True,
    )
    assert json.loads(final.stdout) == dict(games=4, routes=108, columns=4)
    rows = list(live.box.entries())
    assert len(rows) == 1
    assert rows[0]["notes"] == "123? <b>text</b>" and rows[0]["choice"] == "A"
    assert rows[0]["plays"] == {"A": ["poppy", "daisy", "bell"], "B": ["bell"] * 3}
