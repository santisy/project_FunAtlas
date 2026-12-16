"""Small, serial Steam Web API client for public game and tag metadata only."""

import json
import os
import tempfile
import time
from collections.abc import Callable
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

import httpx

HOST = "https://api.steampowered.com/"
QUERY = "IStoreQueryService/Query/v1/"
ITEMS = "IStoreBrowseService/GetItems/v1/"
TAGS = "IStoreService/GetTagList/v1/"
CONTEXT = {"language": "english", "country_code": "US"}
FIELDS = {
    "include_tag_count": 20,
    "include_basic_info": True,
    "include_release": True,
    "include_reviews": True,
}
INTERVAL = 2.1
MAX_BYTES = 8_000_000


def encode(data: object) -> bytes:
    return json.dumps(data, separators=(",", ":"), ensure_ascii=False, sort_keys=True).encode()


def write(path: Path, data: bytes) -> None:
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data)
    os.replace(f.name, path)


def search_request(tags: tuple[int, ...], start: int, count: int, sort: int = 21) -> dict:
    if (
        not tags
        or any(type(t) is not int or t < 1 for t in tags)
        or not 1 <= count <= 500
        or start < 0
    ):
        raise ValueError("Invalid discovery query")
    return dict(
        query=dict(
            start=start,
            count=count,
            sort=sort,
            filters=dict(
                released_only=True,
                type_filters=dict(include_games=True),
                tagids_must_match=[{"tagids": [t]} for t in tags],
            ),
        ),
        context=CONTEXT,
        data_request=FIELDS,
    )


def items_request(apps: list[int]) -> dict:
    if (
        not 1 <= len(apps) <= 35
        or len(set(apps)) != len(apps)
        or any(type(a) is not int or a < 1 for a in apps)
    ):
        raise ValueError("Invalid game batch")
    return dict(
        ids=[dict(appid=app) for app in apps],
        context=CONTEXT,
        data_request={**FIELDS, "include_full_description": True},
    )


class RequestLimit(RuntimeError):
    """A bounded live run can resume from its verified cache."""


class Client:
    """A request budget includes tag lookups and catalog verification batches."""

    def __init__(self, folder: Path, http: httpx.Client | None = None, limit: int = 0):
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        if folder.is_symlink() or folder.stat().st_mode & 0o077:
            raise ValueError("Use a private 0700 directory")
        self.folder = folder
        self.http = http
        self.left = limit
        self.next_read = folder / ".next-read"

    def _call(self, method: str, params: dict) -> dict:
        if self.http is None:
            raise FileNotFoundError("Metadata snapshot unavailable offline")
        if self.left <= 0:
            raise RequestLimit("Steam request budget exhausted, rerun to resume")
        self.left -= 1
        if self.next_read.exists():
            time.sleep(max(0, float(self.next_read.read_bytes()) - time.time()))
        self.http.cookies.clear()
        wait = INTERVAL
        try:
            with self.http.stream(
                "GET",
                HOST + method,
                params={"input_json": encode(params).decode()},
                follow_redirects=False,
                headers={
                    "User-Agent": "FunAtlas/0.4 (game design metadata client)",
                    "Accept": "application/json",
                },
            ) as response:
                if response.status_code == 429:
                    retry = response.headers.get("Retry-After", "")
                    wait = max(120, int(retry) if retry.isdecimal() else 0)
                response.raise_for_status()
                if response.headers.get("x-eresult", "1") != "1":
                    raise ValueError("Steam metadata method failed")
                body = bytearray()
                for part in response.iter_bytes():
                    if len(body) + len(part) > MAX_BYTES:
                        raise ValueError("Steam response size limit reached")
                    body.extend(part)
                return json.loads(body)["response"]
        finally:
            write(self.next_read, str(time.time() + wait).encode())

    def read(self, method: str, params: dict, select: Callable[[dict], dict]) -> dict:
        if method not in {TAGS, QUERY, ITEMS}:
            raise ValueError("Unsupported catalog method")
        key = sha256(encode([method, params])).hexdigest()
        path = self.folder / (key + ".json")
        if path.exists():
            result = json.loads(path.read_bytes())
            checksum = result.pop("checksum")
            if result["key"] != key or sha256(encode(result)).hexdigest() != checksum:
                raise ValueError("Catalog snapshot changed")
            return result
        fields = select(self._call(method, params))
        result = dict(key=key, fetched=datetime.now(UTC).isoformat(), **fields)
        write(path, encode(dict(**result, checksum=sha256(encode(result)).hexdigest())))
        return result


def reduce_item(row: dict) -> dict:
    """Omit account, artwork and publisher metadata even from the private cache."""
    return {
        k: row[k]
        for k in (
            "id",
            "appid",
            "success",
            "type",
            "item_type",
            "visible",
            "name",
            "tagids",
            "release",
            "full_description_bbcode",
        )
        if k in row
    } | {
        "basic_info": {"short_description": row.get("basic_info", {}).get("short_description", "")},
        "reviews": {
            "summary_filtered": {
                "review_count": row.get("reviews", {})
                .get("summary_filtered", {})
                .get("review_count")
            }
        },
    }


def search(client: Client, tags: tuple[int, ...], start: int, count: int, sort: int = 21) -> dict:
    params = search_request(tags, start, count, sort)

    def select(data: dict) -> dict:
        meta = data["metadata"]
        items = data.get("store_items", [])
        ids = [row["appid"] for row in data.get("ids", [])]
        if meta.get("start", 0) != start or len(ids) > count or len(set(ids)) != len(ids):
            raise ValueError("Invalid query page")
        if [row["id"] for row in items] != ids:
            raise ValueError("Query response order or identity mismatch")
        return dict(total=meta["total_matching_records"], rows=[reduce_item(row) for row in items])

    return client.read(QUERY, params, select)


def verify(client: Client, apps: list[int]) -> dict:
    def select(data: dict) -> dict:
        seen = {}
        for item in data.get("store_items", []):
            app = item.get("appid", item["id"])
            if app not in apps or app in seen or app != item["id"]:
                raise ValueError("Unexpected Steam AppID")
            seen[app] = reduce_item(item)
        return dict(rows=[seen.get(app, {"id": app}) for app in apps])

    return client.read(ITEMS, items_request(apps), select)


def english_tags(client: Client) -> dict:
    return client.read(
        TAGS, {"language": "english"}, lambda d: dict(tags=d["tags"], version=d["version_hash"])
    )
