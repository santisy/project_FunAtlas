"""Test the real private entry point and an offline copy. Writes votes only to a disposable DB."""

import argparse
import json
import os
import socket
import sqlite3
import subprocess
import tempfile
import threading
import time
from contextlib import closing
from pathlib import Path

import uvicorn

from funatlas.config import Settings
from funatlas.studio.service import open_library

from .arena_site import sha
from .diner_site import pair, quick_pair
from .host import verify
from .revision import pair as wispwood
from .workbench import service

BROWSER_ENV = {
    "PATH",
    "LANG",
    "HOME",
    "NODE_PATH",
    "PLAYWRIGHT_BROWSERS_PATH",
    "XDG_DATA_DIRS",
    "PLAYWRIGHT_SKIP_VALIDATE_HOST_REQUIREMENTS",
    "LIBGL_ALWAYS_SOFTWARE",
    "GST_PLUGIN_PATH",
    "LD_LIBRARY_PATH",
    "EGL_PLATFORM",
    "LIBGL_DRIVERS_PATH",
    "__EGL_VENDOR_LIBRARY_DIRS",
    "WEBKIT_DISABLE_COMPOSITING_MODE",
}


def check(out: Path, engine: str, *, single=False):
    out.mkdir(parents=True, exist_ok=True)
    target = out.resolve()
    with tempfile.TemporaryDirectory() as tmp, open_library(Settings(), current=True) as lib:
        folder = Path(tmp)
        build = quick_pair if single else pair
        offline, _ = build(online=False)
        offline_file = folder / "offline.html"
        offline_file.write_text(offline)
        online, reference = build(online=True)
        pair_id = next(iter(reference))
        database = folder / "votes.sqlite3"
        private = service(
            lib,
            None,
            database=database,
            current=wispwood(online=True),
            diner=pair(online=True) if single else (online, reference),
            quick=(online, reference) if single else None,
        )
        # Lose exactly one real acknowledgement after the inbox accepts the ballot.
        lost = False

        async def app(scope, receive, send):
            async def response(message):
                nonlocal lost
                if scope["path"] == "/feedback":
                    if message["type"] == "http.response.start":
                        headers = dict(scope["headers"])
                        print(
                            "Vote",
                            message["status"],
                            [headers.get(k) for k in (b"host", b"origin", b"sec-fetch-site")],
                            flush=True,
                        )
                    elif not lost and b'"receipt"' in message.get("body", b""):
                        size = len(message["body"])
                        message = {**message, "body": b"{}".ljust(size)}
                        lost = True
                await send(message)

            await private(scope, receive, response)

        server = uvicorn.Server(
            uvicorn.Config(app, log_level="error", lifespan="off", proxy_headers=False, ws="none")
        )
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
            thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
            thread.start()
            try:
                start = time.monotonic()
                while not server.started:
                    verify(
                        thread.is_alive() and time.monotonic() - start < 10,
                        "Loopback test server failed",
                    )
                    time.sleep(0.03)
                env = {k: v for k, v in os.environ.items() if k in BROWSER_ENV}
                env.setdefault("NODE_PATH", str(Path("eval/v02/node_modules").resolve()))
                subprocess.run(
                    [
                        "node",
                        str(Path(__file__).with_suffix(".cjs")),
                        str(port),
                        str(target),
                        engine,
                        offline_file.as_uri(),
                        "single" if single else "campaign",
                    ],
                    check=True,
                    env=env,
                    timeout=360,
                )
            finally:
                server.should_exit = True
                thread.join(timeout=5)
        verify(lost, "Did not exercise a lost acknowledgement")
        with closing(sqlite3.connect(database)) as db:
            rows = [
                json.loads(v) for (v,) in db.execute("SELECT result FROM votes ORDER BY received")
            ]
        verify(
            len(rows) == 2 and all(row["pair"] == pair_id for row in rows),
            "Lost or duplicated vote",
        )
        verify({r["choice"] for r in rows} == {"Test A", "Neither"}, "Incorrect choice")
        evidence = json.loads((target / (engine + ".json")).read_bytes())
        verify(evidence["exports"] == rows, "Browser exports and actual submissions disagree")
        del evidence["exports"]
        evidence.update(
            database_rows=len(rows),
            online_sha256=sha(online.encode()),
            offline_sha256=sha(offline.encode()),
            pair=pair_id,
        )
        (target / (engine + ".json")).write_text(json.dumps(evidence, indent=2) + "\n")
        print(engine, evidence["pair"], evidence["database_rows"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--engine", choices=("chromium", "webkit"), default="chromium")
    cli.add_argument("--quick", action="store_true")
    options = cli.parse_args()
    check(options.out, options.engine, single=options.quick)
