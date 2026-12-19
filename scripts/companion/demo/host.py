"""Serve one local page. The write-only route accepts a vote for these exact two builds."""

from __future__ import annotations

import json
import os
import re
import sqlite3
import stat
from collections.abc import Iterator
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Literal

from pydantic import Field, StrictInt

from funatlas.studio.reader import no_duplicates
from funatlas.studio.sources import Digest, Record

from .build import Page

ROOT = Path.home() / ".local" / "share" / "funatlas" / "ballots"
HOST = "127.0.0.1"
Flower = Literal["poppy", "daisy", "bell"]
Route = tuple[Flower, Flower, Flower]


class Plays(Record):
    A: Route
    B: Route


class Ballot(Record):
    id: str = Field(pattern=r"^[0-9a-f]{32}$")
    pair: Digest
    a_slot: StrictInt = Field(ge=1, le=2)
    choice: Literal["A", "B", "tie"]
    notes: str = Field(max_length=1000)
    plays: Plays


class Box:
    def __init__(self, root: Path = ROOT):
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        info = root.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_mode & 0o077 or info.st_uid != os.getuid():
            raise ValueError("Use an owner-only directory for ballots.")
        self.path = root / "honey-hop.sqlite3"
        fd = os.open(self.path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
        try:
            info = os.fstat(fd)
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_nlink != 1
                or info.st_mode & 0o077
                or info.st_uid != os.getuid()
            ):
                raise ValueError("Expected a private ballot file.")
        finally:
            os.close(fd)
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS ballots(
                        id TEXT PRIMARY KEY, data TEXT NOT NULL,
                        utc TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")

    def save(self, vote: Ballot) -> bool:
        row = vote.model_dump_json()
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT OR IGNORE INTO ballots(id,data) VALUES (?,?)", (vote.id, row))
            return bool(
                db.execute("SELECT data FROM ballots WHERE id=?", (vote.id,)).fetchone()[0] == row
            )

    def entries(self) -> Iterator[dict[str, Any]]:
        with closing(sqlite3.connect(self.path)) as db:
            for row, utc in db.execute("SELECT data,utc FROM ballots ORDER BY rowid"):
                vote = json.loads(row)
                yield dict(utc=utc, with_funatlas="A" if vote["a_slot"] == 2 else "B", **vote)


class Local(ThreadingHTTPServer):
    def __init__(self, page: Page, box: Box, port: int):
        self.page = page
        self.box = box
        super().__init__((HOST, port), Handler)


class Handler(BaseHTTPRequestHandler):
    server: Local
    timeout = 6

    def log_message(self, *args: object) -> None:
        pass  # Never store a request, note, address or URL in logs.

    def _reply(self, status: int, data: bytes = b"", kind: str = "text/plain") -> None:
        self.send_response_only(status)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header(
            "Content-Security-Policy", self.server.page.policy + "; frame-ancestors 'none'"
        )
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if self.command != "HEAD" and data:
            self.wfile.write(data)

    def _origin(self, *, vote: bool = False) -> bool:
        port = self.server.server_port
        host = self.headers.get("Host")
        if host not in (f"{HOST}:{port}", f"localhost:{port}") or self.headers.get_all("Host") != [
            host
        ]:
            return False
        allowed = [f"http://{host}"]
        origin = self.headers.get_all("Origin")
        return origin == allowed or (origin is None and not vote)

    def do_GET(self) -> None:
        if not self._origin():
            return self._reply(403)
        if self.path != "/":
            return self._reply(404)
        self._reply(200, self.server.page.html, "text/html")

    do_HEAD = do_GET

    def do_POST(self) -> None:
        if self.path != "/ballots":
            return self._reply(404)
        if (
            not self._origin(vote=True)
            or self.headers.get_all("X-FunAtlas-Vote") != ["1"]
            or self.headers.get_all("Sec-Fetch-Site", ["same-origin"]) != ["same-origin"]
        ):
            return self._reply(403)
        if (
            self.headers.get_all("Content-Type") != ["application/json"]
            or "Transfer-Encoding" in self.headers
        ):
            return self._reply(415)
        length = self.headers.get("Content-Length", "")
        if (
            self.headers.get_all("Content-Length") != [length]
            or not re.fullmatch("[0-9]{1,5}", length)
            or not 0 < int(length) <= 8192
        ):
            return self._reply(413)
        try:
            raw = self.rfile.read(int(length))
            if len(raw) != int(length):
                return self._reply(400)
            vote = Ballot.model_validate(
                json.loads(raw.decode("utf-8"), object_pairs_hook=no_duplicates)
            )
        except (ValueError, RecursionError):
            return self._reply(400)
        if vote.pair != self.server.page.pair:
            return self._reply(412)
        try:
            saved = self.server.box.save(vote)
        except sqlite3.Error:
            return self._reply(503)
        if not saved:
            return self._reply(409)
        self._reply(200, json.dumps({"id": vote.id}).encode(), "application/json")
