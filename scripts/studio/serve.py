"""Serve the private SSH playtest. Only the live review mode accepts ballots."""

import argparse
import asyncio
import gzip
import json
import os
import re
import sqlite3
from pathlib import Path

import uvicorn

from funatlas.private import private_listener

from . import arena_feedback, arena_pilot, arena_site, portable

HOME = Path.home() / ".cache/funatlas/v02"
PORT = 8866
# SSH clients may choose a different port on the user's machine.
LOCAL_HOST = re.compile(rb"(?:127\.0\.0\.1|localhost|\[::1\])(?::[0-9]{1,5})?", re.I)
HEADERS = [
    (b"cache-control", b"private, no-store"),
    (b"vary", b"Accept-Encoding"),
    (
        b"content-security-policy",
        b"frame-ancestors 'none'; base-uri 'none'; object-src 'none'; connect-src 'none'; form-action 'none'",
    ),
    (b"cross-origin-resource-policy", b"same-origin"),
    (b"cross-origin-opener-policy", b"same-origin"),
    (b"referrer-policy", b"no-referrer"),
    (b"permissions-policy", b"camera=(), microphone=(), geolocation=(), payment=()"),
    (b"x-frame-options", b"DENY"),
    (b"x-content-type-options", b"nosniff"),
    (b"x-robots-tag", b"noindex, nofollow"),
]


async def receive_vote(receive, headers, inbox):
    if headers.get(b"content-type", b"").partition(b";")[0].lower() != b"application/json":
        return 415, b""
    data = bytearray()
    try:
        async with asyncio.timeout(5):
            while True:
                message = await receive()
                if message["type"] != "http.request":
                    return 400, b""
                chunk = message.get("body", b"")
                if len(data) + len(chunk) > 8192:
                    return 413, b""
                data.extend(chunk)
                if not message.get("more_body"):
                    break
        ballot = arena_feedback.Ballot.model_validate_json(data)
        receipt = await asyncio.to_thread(inbox.save, ballot)
        return 200, json.dumps({"receipt": receipt}).encode()
    except ValueError:
        return 400, b""
    except (TimeoutError, OSError, sqlite3.Error):
        return 503, b""


def service(*, pilot=False, playtest=False, database=arena_feedback.DATABASE):
    inbox = None
    if playtest:
        game, catalog = arena_pilot.playtest(online=True)
        inbox = arena_feedback.Inbox(database, catalog)
    else:
        game = arena_pilot.checked() if pilot else arena_site.page()
    pages = {
        b"/": game.encode(),
        b"/Tidepost.html": portable.tidepost().encode(),
        b"/FunAtlas-v0.2.html": portable.atlas().encode(),
    }
    compressed = {key: gzip.compress(body, compresslevel=4, mtime=0) for key, body in pages.items()}

    async def app(scope, receive, send):
        if scope["type"] != "http":
            return
        headers = dict(scope["headers"])
        host = headers.get(b"host", b"")
        location = scope.get("raw_path", b"")
        if (
            inbox is not None
            and scope["method"] == "POST"
            and location == b"/feedback"
            and not scope["query_string"]
            and LOCAL_HOST.fullmatch(host)
            and headers.get(b"origin") == b"http://" + host
            and headers.get(b"sec-fetch-site", b"same-origin") == b"same-origin"
        ):
            status, result = await receive_vote(receive, headers, inbox)
            await send(
                {
                    "type": "http.response.start",
                    "status": status,
                    "headers": [
                        *HEADERS,
                        (b"content-type", b"application/json"),
                        (b"content-length", str(len(result)).encode()),
                    ],
                }
            )
            await send({"type": "http.response.body", "body": result})
            return
        # A click on a private link can originate in another site. Allow only a
        # user-activated, top-level navigation. Background and frame requests stay blocked.
        direct_click = (
            headers.get(b"sec-fetch-mode") == b"navigate"
            and headers.get(b"sec-fetch-dest") == b"document"
            and headers.get(b"sec-fetch-user") == b"?1"
        )
        allowed = (
            LOCAL_HOST.fullmatch(host)
            and (
                headers.get(b"sec-fetch-site", b"none") in {b"same-origin", b"none"} or direct_click
            )
            and headers.get(b"origin", b"http://" + host) == b"http://" + host
            and scope["method"] in {"GET", "HEAD"}
            and location in pages
            and not scope["query_string"]
        )
        encodings = {e.strip().lower() for e in headers.get(b"accept-encoding", b"").split(b",")}
        gzipped = allowed and b"gzip" in encodings
        payload = compressed if gzipped else pages
        body = payload[location] if allowed else b""
        extra = [(b"content-encoding", b"gzip")] if gzipped else []
        policy = HEADERS
        if inbox is not None and allowed and location == b"/":
            policy = [
                (k, v.replace(b"connect-src 'none'", b"connect-src 'self'")) for k, v in HEADERS
            ]
        await send(
            {
                "type": "http.response.start",
                "status": 200 if allowed else 404,
                "headers": [
                    *policy,
                    *extra,
                    (b"content-type", b"text/html; charset=utf-8"),
                    (b"content-length", str(len(body)).encode()),
                ],
            }
        )
        await send(
            {"type": "http.response.body", "body": b"" if scope["method"] == "HEAD" else body}
        )

    return app


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--loopback", action="store_true", help="Listen only on 127.0.0.1:8866")
    builds = parser.add_mutually_exclusive_group()
    builds.add_argument(
        "--pilot", action="store_true", help="Serve the independently tested first pair"
    )
    builds.add_argument(
        "--playtest", action="store_true", help="Serve the first pair with Wisp energy feedback"
    )
    args = parser.parse_args()
    os.umask(0o077)
    server = uvicorn.Server(
        uvicorn.Config(
            service(pilot=args.pilot, playtest=args.playtest),
            host="127.0.0.1",
            port=PORT,
            lifespan="off",
            interface="asgi3",
            proxy_headers=False,
            log_level="warning",
            server_header=False,
            access_log=False,
            limit_concurrency=16,
            timeout_keep_alive=5,
            ws="none",
        )
    )
    if args.loopback:
        server.run()
        return
    with private_listener(HOME) as sock:
        print(f"Private socket: {HOME / 'web.sock'}", flush=True)
        print(f"Local URL after SSH forwarding: http://127.0.0.1:{PORT}", flush=True)
        server.run(sockets=[sock])


if __name__ == "__main__":
    main()
