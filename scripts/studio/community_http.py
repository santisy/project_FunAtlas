"""Bounded, resumable reads of public discussion pages. Discard the HTTP body after parsing."""

import json
import os
import tempfile
import time
from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import httpx

AGENT = "FunAtlas/0.4 (noncommercial game design research)"
MAX_BYTES = 2_500_000


def private_dir(path: Path) -> None:
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.is_symlink() or path.stat().st_mode & 0o077:
        raise ValueError("Use a private 0700 capture directory")


def write(path: Path, data: bytes) -> None:
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        out.write(data)
    os.replace(out.name, path)


def encode(data: object) -> bytes:
    return (json.dumps(data, sort_keys=True, ensure_ascii=False) + "\n").encode()


def origin(url: str) -> str:
    u = urlsplit(url)
    host = u.netloc
    if (
        u.scheme != "https"
        or host != u.hostname
        or not (host in {"lemmy.world", "itch.io"} or host.endswith(".itch.io"))
    ):
        raise ValueError("Unexpected discussion origin")
    return f"https://{host}"


class Capture:
    """Only parsed data enters the private cache. An offline miss never fetches."""

    def __init__(self, root: Path, *, client: httpx.Client | None = None, limit: int = 0):
        private_dir(root)
        self.root = root
        self.client = client
        self.left = limit
        self.rules: dict[str, RobotFileParser] = {}
        self.next_request = root / ".next-request"
        self.after = float(self.next_request.read_bytes()) if self.next_request.exists() else 0.0
        self.metrics: Counter[str] = Counter()

    def _defer(self, seconds: int) -> None:
        self.after = time.time() + seconds
        write(self.next_request, str(self.after).encode())

    def _read(self, url: str, delay: int) -> bytes:
        if not self.client or self.left <= 0:
            raise StopIteration
        self.left -= 1
        time.sleep(max(0.0, self.after - time.time()))
        self._defer(delay)
        try:
            self.client.cookies.clear()
            with self.client.stream(
                "GET", url, follow_redirects=False, headers={"User-Agent": AGENT}
            ) as response:
                response.raise_for_status()
                body = bytearray()
                for chunk in response.iter_bytes():
                    if len(body) + len(chunk) > MAX_BYTES:
                        raise ValueError("Discussion response exceeds size bound")
                    body.extend(chunk)
                return bytes(body)
        finally:
            self._defer(delay)

    def _allowed(self, url: str) -> int:
        base = origin(url)
        delay = 61 if base == "https://lemmy.world" else 2
        if base not in self.rules:
            robots = self._read(base + "/robots.txt", delay)
            parser = RobotFileParser()
            parser.parse(robots.decode().splitlines())
            self.rules[base] = parser
            self._defer(max(delay, parser.crawl_delay(AGENT) or 0))
        rules = self.rules[base]
        if not rules.can_fetch(AGENT, url):
            raise PermissionError("Page excluded by robots.txt")
        return max(delay, rules.crawl_delay(AGENT) or 0)

    def page(self, url: str, parse: Callable[[bytes], dict]) -> dict | None:
        origin(url)
        path = self.root / (sha256(url.encode()).hexdigest() + ".json")
        if path.is_file():
            cached = json.loads(path.read_bytes())
            digest = cached.pop("digest")
            if cached["url"] != url or digest != sha256(encode(cached)).hexdigest():
                raise ValueError("Changed discussion snapshot")
            if cached["status"] != 200:
                self.metrics[f"http_{cached['status']}"] += 1
            return cached
        if self.client is None:
            self.metrics["cache_misses"] += 1
            return None
        delay = self._allowed(url)
        try:
            body = self._read(url, delay)
        except httpx.HTTPStatusError as error:
            if error.response.status_code not in {301, 302, 404, 410}:
                raise
            data = {"status": error.response.status_code}
            self.metrics[f"http_{data['status']}"] += 1
        else:
            data = {"status": 200, "sha256": sha256(body).hexdigest(), **parse(body)}
        data.update(url=url, fetched=datetime.now(UTC).isoformat())
        write(path, encode({**data, "digest": sha256(encode(data)).hexdigest()}))
        return data
