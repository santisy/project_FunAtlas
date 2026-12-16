"""Private desktop over an SSH tunnel. No upload surface, external assets or vote reads."""

import argparse
import asyncio
import base64
import gzip
import json
import os
import sqlite3
from contextlib import ExitStack
from pathlib import Path

import uvicorn
from psycopg import OperationalError
from pydantic import ValidationError

from funatlas.config import Settings
from funatlas.flash import Flash
from funatlas.studio.design_model import DesignModel
from funatlas.studio.desk import dispatch
from funatlas.studio.notices import notice
from funatlas.studio.reader import no_duplicates
from funatlas.studio.revisions import enable
from funatlas.studio.service import open_library

from .arena_feedback import DATABASE, Inbox
from .arena_pilot import playtest
from .arena_site import ROOT, sha, web_art
from .revision import pair
from .serve import HEADERS, LOCAL_HOST, PORT, receive_vote

WEB = Path(__file__).with_name("workbench")
CSP = (
    b"default-src 'none'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'; "
    b"script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; form-action 'none'"
)
ROUTES = {
    b"/api/" + name.encode(): name
    for name in (
        "overview",
        "titles",
        "search",
        "evidence",
        "perspectives",
        "timeline",
        "consult",
        "feedback",
    )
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


def sky_files(html: str) -> tuple[bytes, dict[str, tuple[bytes, bytes]]]:
    """Split the standalone bundle for private browser caching over an SSH tunnel."""
    page = html.encode()
    images = {}
    root = ROOT / "eval/v04/trials/web"
    manifest = json.loads((root / "manifest.json").read_bytes())
    for name in ("sky", "ship", "cards"):
        data = (root / f"{name}.webp").read_bytes()
        digest = sha(data)
        if digest != manifest[name]["webp"]:
            raise ValueError("Changed playtest image")
        path = f"/art/{name}-{digest[:16]}.webp".encode()
        images[name] = path, data
        page = page.replace(b"data:image/webp;base64," + base64.b64encode(data), path)
    return page, images


def service(
    lib, model, *, current=None, diner=None, quick=None, sky=None, database=DATABASE, explorer=None
):
    if explorer is not None:
        from .field.atlas import verified_file

        if not sky:
            raise ValueError("The offline explorer requires the expanded studio")
        verified_file(explorer, lib.pack.revision)
    old, legacy = playtest(online=True, studio=True)
    primary, catalog = current if current else (old, legacy)
    root = sky or quick or diner
    ballots = {**legacy, **catalog}
    for trial in (diner, quick, sky):
        if trial:
            for key, builds in trial[1].items():
                if key in ballots and ballots[key] != builds:
                    raise ValueError("Conflicting vote metadata")
                ballots[key] = builds
    inbox = Inbox(database, ballots)
    images = {name: (url.encode(), data) for name, url, data in web_art(diner=bool(diner or quick))}
    home = (root[0] if root else primary).encode()
    if sky:
        home, artwork = sky_files(sky[0])
        images.update(artwork)

    def studio_file(name):
        data = (WEB / name).read_bytes()
        if sky and name == "index.html":
            if explorer is not None:
                data = data.replace(
                    b'<div class="measures" id="scope">',
                    b'<p class="fine"><a href="/atlas" target="_blank" rel="noopener noreferrer">'
                    b"Open the evidence explorer in a new tab &#8599;</a></p>"
                    b'<div class="measures" id="scope">',
                )
            data = (
                data.replace(b"v0.2", b"v0.4")
                .replace(
                    "Dataset · Steam".encode(),
                    "Dataset · Steam, public discussions and Wikipedia".encode(),
                )
                .replace(b"Roguelike deckbuilders", b"Game design evidence")
                .replace(b"Two journeys through Wispwood", b"Two ways to design Sky Post")
                .replace(b"Wispwood", b"Sky Post")
                .replace(
                    b"A little fox carrying the last living light",
                    b"A courier ship crossing the clouds",
                )
                .replace(
                    b"Carry a light through three forest gates.",
                    b"Deliver the mail in five flights.",
                )
                .replace(
                    b'"/original" class="light">Original pair',
                    b'"/quick" class="light">Midnight Noodle Club',
                )
                .replace(
                    b"A shared brief leaves room for different layouts and rules.",
                    b"Each pair shares the same artwork, controls and time limits.",
                )
                .replace(
                    b"My courier deckbuilder has long, empty stretches. What decision could make travel interesting?",
                    b"In my five-flight delivery game, how could I show the cost of taking a shortcut?",
                )
            )
        elif root and name == "index.html":
            data = (
                data.replace(b"v0.2", b"v0.3")
                .replace(b"Roguelike deckbuilders", b"Game design evidence")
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
        return data.replace(
            b"/forest.png", images["sky" if sky else "assets/scene.png"][0]
        ).replace(b"/courier.png", images["ship" if sky else "assets/hero.png"][0])

    files = {
        b"/": (b"text/html; charset=utf-8", home, True),
        b"/brand.svg": (b"image/svg+xml", (ROOT / "brand/favicon.svg").read_bytes(), False),
        b"/original": (b"text/html; charset=utf-8", old.encode(), True),
        b"/studio": (b"text/html; charset=utf-8", studio_file("index.html"), False),
        b"/studio.css": (b"text/css; charset=utf-8", studio_file("style.css"), False),
        b"/studio.js": (b"text/javascript; charset=utf-8", (WEB / "app.js").read_bytes(), False),
        **{url: (b"image/webp", data, False) for url, data in images.values()},
    }
    if explorer is not None:
        files[b"/atlas"] = (b"text/html; charset=utf-8", explorer, True)
    if root:
        files[b"/wispwood"] = (b"text/html; charset=utf-8", primary.encode(), True)
        files.update({url.encode(): (b"image/webp", data, False) for _, url, data in web_art()})
    for path, trial in ((b"/quick", quick), (b"/diner", diner)):
        if trial:
            files[path] = (b"text/html; charset=utf-8", trial[0].encode(), True)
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
        except (ValidationError, ValueError, RecursionError) as error:
            return await reply(400, json.dumps({"error": notice(error)}).encode())
        except RuntimeError as error:
            return await reply(503, json.dumps({"error": notice(error)}).encode())
        except (TimeoutError, sqlite3.Error, OSError, OperationalError):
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
    version.add_argument(
        "--sky", action="store_true", help="Serve both Sky Post pairs and the expanded studio"
    )
    cli.add_argument(
        "--live", action="store_true", help="Allow explicit design questions to use DeepSeek Flash"
    )
    cli.add_argument(
        "--explorer", type=Path, help="Serve the browser-verified release explorer with --sky"
    )
    args = cli.parse_args()
    os.umask(0o077)
    with ExitStack() as stack:
        newest = quick = sky = None
        if args.diner or args.quick or args.sky:
            from .diner_site import pair as dinner

            newest = dinner(online=True)
        if args.quick or args.sky:
            from .diner_site import quick_pair

            quick = quick_pair(online=True)
        if args.sky:
            from .trial4.site import pair as flights

            sky = flights(online=True)
        lib = stack.enter_context(
            open_library(Settings(), current=args.diner or args.quick, expanded=args.sky)
        )
        if args.sky:
            lib = enable(lib)
        model = DesignModel(stack.enter_context(Flash())) if args.live else None
        uvicorn.run(
            service(
                lib,
                model,
                current=None if args.pilot else pair(online=True),
                diner=newest,
                quick=quick,
                sky=sky,
                explorer=args.explorer.read_bytes() if args.explorer else None,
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
