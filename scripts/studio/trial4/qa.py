"""Exercise a private throw-away workbench with no access to real votes or AI services."""

import argparse
import json
import os
import re
import socket
import sqlite3
import subprocess
import tempfile
import threading
import time
from contextlib import closing
from pathlib import Path

import uvicorn

from funatlas.studio.engine import encode

from ..arena_feedback import from_export
from ..arena_site import read, sha
from ..diner_check import BROWSER_ENV
from ..host import verify
from ..workbench import service, sky_files
from .domain import HERE
from .reviewer import position
from .site import pair


def state_proofs(html):
    """Bind every browser-visible game state to the separate Python reconstruction."""
    block = re.search(r'<script id="data" type="application/json">(.*?)</script>', html)
    verify(block is not None, "Missing study data")
    proofs = {}
    for study in json.loads(block[1])["studies"]:
        for side in study["sides"]:
            chart = side["final"]["chart"]
            proofs[side["meta"]["sha256"]] = {
                seed: sha(encode([position(chart, int(seed), p) for p in sorted(nodes)]).encode())
                for seed, nodes in chart["skies"].items()
            }
    return proofs


def check(out: Path, engine: str):
    out.mkdir(parents=True, exist_ok=True)
    offline, catalog = pair(online=False)
    online, allowed = pair(online=True)
    verify(allowed == catalog, "Different offline and online comparisons")
    delivered, assets = sky_files(online)
    expected = {path.decode(): sha(data) for path, data in assets.values()}
    verify(len(expected) == 3 and b"data:image/webp;base64" not in delivered, "Unsplit artwork")
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        source = folder / "offline.html"
        source.write_text(offline)
        database = folder / "votes.sqlite3"
        private = service(None, None, database=database, sky=(online, allowed))
        lost = False
        posts = []
        receipts = []
        observed = {}

        async def app(scope, receive, send):
            async def response(message):
                nonlocal lost
                path = scope["path"]
                if path in expected:
                    if message["type"] == "http.response.start":
                        headers = dict(message["headers"])
                        verify(
                            message["status"] == 200
                            and headers[b"cache-control"] == b"private, max-age=604800, immutable"
                            and headers[b"content-type"] == b"image/webp",
                            "Uncacheable artwork",
                        )
                    elif message["type"] == "http.response.body":
                        observed[path] = sha(message["body"])
                        verify(observed[path] == expected[path], "Different served image")
                if scope["path"] == "/feedback":
                    if message["type"] == "http.response.start":
                        posts.append(message["status"])
                    elif b'"receipt"' in message.get("body", b""):
                        receipts.append(json.loads(message["body"])["receipt"])
                        if not lost:
                            # Drop one genuine acknowledgement only after a successful write.
                            message = {**message, "body": b"{}".ljust(len(message["body"]))}
                            lost = True
                await send(message)

            await private(scope, receive, response)

        server = uvicorn.Server(
            uvicorn.Config(app, log_level="error", lifespan="off", proxy_headers=False, ws="none")
        )
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            worker = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
            worker.start()
            try:
                start = time.monotonic()
                while not server.started:
                    verify(
                        worker.is_alive() and time.monotonic() - start < 10, "Test server failed"
                    )
                    time.sleep(0.03)
                env = {k: v for k, v in os.environ.items() if k in BROWSER_ENV}
                env.setdefault("NODE_PATH", str(Path("eval/v02/node_modules").resolve()))
                subprocess.run(
                    [
                        "node",
                        str(HERE / "qa.cjs"),
                        str(sock.getsockname()[1]),
                        engine,
                        source.as_uri(),
                        str(out.resolve()),
                        str(folder / "trace.json"),
                        json.dumps(list(expected)),
                    ],
                    check=True,
                    env=env,
                    timeout=480,
                )
            finally:
                server.should_exit = True
                worker.join(timeout=5)
        verify(lost and posts == [200, 200, 200], "Missing or extra delivery attempt")
        verify(len(receipts) == 3 and receipts[0] == receipts[1] != receipts[2], "Receipt drift")
        verify(observed == expected, "A shared asset was not requested")
        with closing(sqlite3.connect(database)) as db:
            votes = [
                json.loads(row[0])
                for row in db.execute("SELECT result FROM votes ORDER BY received")
            ]
        qa = read(folder / "trace.json")
        verify(qa["stateHashes"] == state_proofs(offline), "UI and independent game data differ")
        verify(
            len(votes) == 2 and {v["pair"] for v in votes} == set(allowed),
            "Vote lost or duplicated",
        )
        verify(qa.pop("online") == votes, "Server result differs from browser export")
        local = qa.pop("offline")
        verify(
            len(local) == 2 and {v["pair"] for v in local} == set(allowed), "Offline result lost"
        )
        choices = {from_export(v, catalog).choice for v in votes + local}
        verify(choices == {"A", "B", "neither", "tie"}, "Incorrect preference mapping")
        qa.update(
            privateInboxRows=len(votes),
            successfulPosts=len(posts),
            droppedReceipt=lost,
            retryMatched=receipts[0] == receipts[1],
            artwork=observed,
            onlineSHA=sha(delivered),
            onlineBundleSHA=sha(online.encode()),
            offlineSHA=sha(offline.encode()),
            pairIDs=list(allowed),
        )
        (out / f"{engine}.json").write_text(json.dumps(qa, indent=2) + "\n")
        print(engine, qa["version"], qa["states"], qa["privateInboxRows"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--engine", choices=("chromium", "webkit"), default="chromium")
    options = parser.parse_args()
    check(options.out, options.engine)
