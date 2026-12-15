"""Private desktop over an SSH tunnel. No upload surface, external assets or vote reads."""

import argparse
import asyncio
import gzip
import json
import os
import sqlite3
from contextlib import ExitStack
from pathlib import Path

import uvicorn
from pydantic import ValidationError

from funatlas.config import Settings
from funatlas.flash import Flash
from funatlas.studio.design_model import DesignModel
from funatlas.studio.desk import dispatch
from funatlas.studio.reader import no_duplicates
from funatlas.studio.service import open_library

from .arena_feedback import DATABASE, Inbox
from .arena_pilot import playtest
from .arena_site import web_art
from .revision import pair
from .serve import HEADERS, LOCAL_HOST, PORT, receive_vote

WEB = Path(__file__).with_name("workbench")
CSP = (
    b"default-src 'none'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'; "
    b"script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; form-action 'none'"
)
ROUTES = {
    b"/api/" + name.encode(): name
    for name in ("overview", "titles", "search", "evidence", "consult")
}


def response_headers(mime, *, game=False):
    headers = [(k, v) for k, v in HEADERS if k != b"content-security-policy"]
    policy = CSP
    if game:
        policy = b"frame-ancestors 'none'; base-uri 'none'; object-src 'none'; connect-src 'self'; form-action 'none'"
    return [*headers, (b"content-security-policy", policy), (b"content-type", mime)]


async def body(receive):
    data = bytearray()
    async with asyncio.timeout(8):
        while True:
            msg = await receive()
            if msg["type"] != "http.request":
                raise ValueError("Disconnected")
            data.extend(msg.get("body", b""))
            if len(data) > 512 * 1024:
                raise OverflowError
            if not msg.get("more_body"):
                return json.loads(data, object_pairs_hook=no_duplicates)


def service(lib, model, *, current=None, diner=None, quick=None, database=DATABASE):
    old, legacy = playtest(online=True, studio=True)
    primary, catalog = current if current else (old, legacy)
    root = quick or diner
    inbox = Inbox(
        database,
        {**legacy, **catalog, **(diner[1] if diner else {}), **(quick[1] if quick else {})},
    )
    images = {name: (url.encode(), data) for name, url, data in web_art(diner=bool(root))}

    def studio_file(name):
        data = (WEB / name).read_bytes()
        if root and name == "index.html":
            data = (
                data.replace(b"v0.2", b"v0.3")
                .replace(b"Two journeys through Wispwood", b"Midnight Noodle Club")
                .replace(b"Wispwood", b"Midnight Noodle Club")
                .replace(
                    b"A little fox carrying the last living light", b"Four cats waiting for dinner"
                )
                .replace(
                    b"Carry a light through three forest gates.",
                    b"Serve two cats in a single round. Try both games and vote."
                    if quick
                    else b"Serve three shifts at a riverside ramen stand.",
                )
                .replace(
                    b'"/original" class="light">Original pair',
                    b'"/wispwood" class="light">Wispwood archive',
                )
                .replace(
                    b"My courier deckbuilder has long, empty stretches. What decision could make travel interesting?",
                    b"In a five-play cooking game, how can I make a card\x27s next effect easier to predict?"
                    if quick
                    else b"My cooking game rewards the same first move every shift. How could the next order change that choice?",
                )
            )
        return data.replace(b"/forest.png", images["assets/scene.png"][0]).replace(
            b"/courier.png", images["assets/hero.png"][0]
        )

    files = {
        b"/": (b"text/html; charset=utf-8", (root[0] if root else primary).encode(), True),
        b"/original": (b"text/html; charset=utf-8", old.encode(), True),
        b"/studio": (b"text/html; charset=utf-8", studio_file("index.html"), False),
        b"/studio.css": (b"text/css; charset=utf-8", studio_file("style.css"), False),
        b"/studio.js": (b"text/javascript; charset=utf-8", (WEB / "app.js").read_bytes(), False),
        **{url: (b"image/webp", data, False) for url, data in images.values()},
    }
    if root:
        files[b"/wispwood"] = (b"text/html; charset=utf-8", primary.encode(), True)
        files.update({url.encode(): (b"image/webp", data, False) for _, url, data in web_art()})
    zipped = {
        k: gzip.compress(v, compresslevel=3, mtime=0)
        for k, (_, v, _) in files.items()
        if not k.endswith(b".webp")
    }
    consulting = asyncio.Semaphore(2)

    async def app(scope, receive, send):
        if scope["type"] != "http":
            return
        method = scope["method"]
        headers = dict(scope["headers"])
        host = headers.get(b"host", b"")
        path = scope.get("raw_path", b"")
        origin = headers.get(b"origin")
        site = headers.get(b"sec-fetch-site", b"none")
        direct = (
            headers.get(b"sec-fetch-mode") == b"navigate"
            and headers.get(b"sec-fetch-dest") == b"document"
            and headers.get(b"sec-fetch-user") == b"?1"
        )

        async def reply(
            status, data=b"", mime=b"application/json", *, game=False, compressed=False
        ):
            fields = response_headers(mime, game=game)
            if mime == b"image/webp":
                fields = [(k, v) for k, v in fields if k != b"cache-control"]
                fields.append((b"cache-control", b"private, max-age=604800, immutable"))
            if compressed:
                fields.append((b"content-encoding", b"gzip"))
            fields.append((b"content-length", str(len(data)).encode()))
            await send({"type": "http.response.start", "status": status, "headers": fields})
            await send({"type": "http.response.body", "body": b"" if method == "HEAD" else data})

        if (
            not LOCAL_HOST.fullmatch(host)
            or scope["query_string"]
            or origin not in (None, b"http://" + host)
        ):
            return await reply(404)
        if (
            method in {"GET", "HEAD"}
            and path in files
            and (site in {b"none", b"same-origin"} or direct)
        ):
            mime, page, game = files[path]
            gz = path in zipped and b"gzip" in [
                x.strip() for x in headers.get(b"accept-encoding", b"").split(b",")
            ]
            return await reply(200, zipped[path] if gz else page, mime, game=game, compressed=gz)
        if (
            method != "POST"
            or origin != b"http://" + host
            or headers.get(b"sec-fetch-site", b"same-origin") != b"same-origin"
        ):
            return await reply(404)
        if path == b"/feedback":
            status, response = await receive_vote(receive, headers, inbox)
            return await reply(status, response)
        if path not in ROUTES or headers.get(b"x-funatlas") != b"studio":
            return await reply(404)
        if headers.get(b"content-type", b"").partition(b";")[0].lower() != b"application/json":
            return await reply(415)
        try:
            data = await body(receive)
            name = ROUTES[path]
            if name == "consult":
                if consulting.locked():
                    return await reply(
                        429, b'{"error":"Both design sessions are busy. Try again shortly."}'
                    )
                async with consulting:
                    result = await asyncio.to_thread(dispatch, lib, model, name, data)
            else:
                result = await asyncio.to_thread(dispatch, lib, model, name, data)
            return await reply(200, json.dumps(result, ensure_ascii=False).encode())
        except OverflowError:
            return await reply(413)
        except (ValidationError, ValueError, RecursionError):
            return await reply(400, b'{"error":"Check the input length, game and evidence keys."}')
        except RuntimeError as error:
            text = str(error)
            if not text.startswith(
                ("Flash ", "Daily Flash ", "DeepSeek ", "The provider ", "The model ")
            ):
                text = "The service could not complete this request."
            return await reply(503, json.dumps({"error": text}).encode())
        except (TimeoutError, sqlite3.Error, OSError):
            return await reply(
                503, b'{"error":"The request timed out or storage was unavailable."}'
            )

    return app


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--port", type=int, default=PORT)
    version = cli.add_mutually_exclusive_group()
    version.add_argument("--pilot", action="store_true", help="Show only the archived pilot pair")
    version.add_argument(
        "--diner", action="store_true", help="Serve the v0.3 study and keep both older editions"
    )
    version.add_argument("--quick", action="store_true", help="Serve the single-round study")
    cli.add_argument(
        "--live", action="store_true", help="Allow explicit design questions to use DeepSeek Flash"
    )
    args = cli.parse_args()
    os.umask(0o077)
    with ExitStack() as stack:
        newest = quick = None
        if args.diner or args.quick:
            from .diner_site import pair as dinner

            newest = dinner(online=True)
        if args.quick:
            from .diner_site import quick_pair

            quick = quick_pair(online=True)
        lib = stack.enter_context(open_library(Settings(), current=args.diner or args.quick))
        model = DesignModel(stack.enter_context(Flash())) if args.live else None
        uvicorn.run(
            service(
                lib,
                model,
                current=None if args.pilot else pair(online=True),
                diner=newest,
                quick=quick,
            ),
            host="127.0.0.1",
            port=args.port,
            access_log=False,
            proxy_headers=False,
            server_header=False,
            lifespan="off",
            ws="none",
            log_level="warning",
        )


if __name__ == "__main__":
    main()
