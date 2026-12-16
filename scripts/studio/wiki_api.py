"""Polite, resumable, serial reads from WDQS and the English Wikipedia Action API."""

import gzip
import json
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from hashlib import sha256
from pathlib import Path
from typing import Any

import httpx

QUERY = "https://query.wikidata.org/sparql"
WIKIPEDIA = "https://en.wikipedia.org/w/api.php"
UA = (
    "FunAtlasWiki/0.4 (https://github.com/santisy/project_FunAtlas; public research) "
    f"httpx/{httpx.__version__}"
)


@dataclass(frozen=True)
class Snapshot:
    fetched: datetime
    payload: dict[str, Any]


def retry_after(value: str | None, now: datetime) -> float:
    if not value:
        return 0
    if value.isdecimal():
        return float(value)
    return max(0, (parsedate_to_datetime(value) - now).total_seconds())


class Wikimedia:
    """A cache miss is an error unless the caller explicitly requests live reads."""

    def __init__(self, directory: Path, client: httpx.Client, *, live: bool = False):
        self.root = directory
        self.client = client
        self.live = live
        self.next_time = 0.0
        self.requests = 0
        self.reused = 0

    def get(self, endpoint: str, parameters: dict[str, str | int]) -> Snapshot:
        if endpoint not in {QUERY, WIKIPEDIA}:
            raise ValueError("Unexpected Wikimedia endpoint")
        params = {**parameters, "format": "json"}
        if endpoint == WIKIPEDIA:
            params.update(formatversion=2, maxlag=5)
        url = httpx.URL(endpoint, params=sorted(params.items()))
        key = sha256(str(url).encode()).hexdigest()
        target = self.root / f"{key}.json.gz"
        if target.exists():
            row = json.loads(gzip.decompress(target.read_bytes()))
            if row["key"] != key:
                raise ValueError("Wrong cached response")
            self.reused += 1
            return Snapshot(datetime.fromisoformat(row["fetched"]), row["payload"])
        if not self.live:
            raise FileNotFoundError(f"Missing private response {key}. Use --live to fetch.")
        data = self.fetch(url)
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        encoded = json.dumps(
            {"key": key, "fetched": data.fetched.isoformat(), "payload": data.payload},
            ensure_ascii=False,
        ).encode()
        tmp = target.with_suffix(".tmp")
        tmp.write_bytes(gzip.compress(encoded, compresslevel=1, mtime=0))
        tmp.chmod(0o600)
        tmp.replace(target)
        return data

    def fetch(self, url: httpx.URL) -> Snapshot:
        for attempt in range(4):
            delay = self.next_time - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            self.requests += 1
            try:
                resp = self.client.get(
                    url, headers={"User-Agent": UA, "Accept": "application/json"}
                )
            except httpx.TransportError:
                if attempt == 3:
                    raise
                self.next_time = time.monotonic() + 5 * 2**attempt
                continue
            now = datetime.now(UTC)
            self.next_time = time.monotonic() + 1.25
            if resp.status_code not in {429, 500, 502, 503, 504}:
                resp.raise_for_status()
                payload = resp.json()
                if "error" not in payload:
                    # A single cutoff-bounded revision is intentional. Older
                    # revisions after that one need no additional request.
                    complete = (
                        url.params.get("rvlimit") == "1"
                        and url.params.get("rvdir") == "older"
                        and set(payload.get("continue", {})) == {"rvcontinue", "continue"}
                    )
                    if "warnings" in payload or ("continue" in payload and not complete):
                        raise ValueError("Refusing incomplete Wikimedia response")
                    return Snapshot(now, payload)
                code = payload["error"]["code"]
                if code not in {"maxlag", "ratelimited", "readonly"}:
                    raise ValueError(f"Wikimedia rejected request ({code})")
            wait = max(5 * 2**attempt, retry_after(resp.headers.get("Retry-After"), now))
            self.next_time = time.monotonic() + wait
        raise RuntimeError("Wikimedia is busy. Resume later from the same private cache.")
