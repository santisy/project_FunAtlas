"""Bounded discovery by Steam tag, then batched L0 metadata and L2 cues. No bodies on disk."""

import argparse
import html
import json
import re
import time
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

import httpx

from .capture import ROOT
from .titles import display

SEARCH = "https://store.steampowered.com/search/results/"
ITEMS = "https://api.steampowered.com/IStoreBrowseService/GetItems/v1/"
TAG = 1091588
PAGE = 100
BATCH = 35
MAX_PAGES = 32
PROTOCOL = "steam-english-20261215.1"


def settings():
    topics = json.loads((ROOT / "topics.json").read_bytes())
    return {r["id"]: re.compile(r"\b(?:" + r["scan"] + r")\b", re.I) for r in topics}


def normalize(bbcode):
    """Offsets refer to this normalized English description, including paragraph breaks."""
    plain = re.sub(
        r"\[(img|previewyoutube|video)\b[^\]]*\].*?\[/\1\]", " ", bbcode, flags=re.I | re.S
    )
    plain = re.sub(
        r"\[/?(?:p|li|\*|h\d|br|list|olist|table|tr|hr)(?:\s[^\]]*)?\]", "\n", plain, flags=re.I
    )
    plain = re.sub(r"\[/?[a-zA-Z][^\]\r\n]{0,1500}\]|https?://\S+", "", plain)
    lines = [" ".join(line.split()) for line in html.unescape(plain).splitlines()]
    return "\n".join(line for line in lines if line)


def text_of(item):
    return normalize(
        item.get("full_description_bbcode")
        or item.get("basic_info", {}).get("short_description", "")
    )


def request(client, url, params):
    for attempt in range(3):
        try:
            response = client.get(url, params=params)
            if response.status_code != 429 and response.status_code < 500:
                return response.raise_for_status().json()
            wait = response.headers.get("Retry-After")
            if wait and (not wait.isdigit() or int(wait) > 60):
                raise ValueError("Respecting upstream throttling. Resume later.")
        except httpx.TransportError:
            wait = None
        if attempt != 2:
            time.sleep(max(int(wait or 0), 4 * (attempt + 1)))
    raise ValueError("Feed unavailable. Resume from recorded pages later.")


def discover(client, offset):
    data = request(
        client,
        SEARCH,
        dict(
            tags=TAG,
            category1=998,
            ignore_preferences=1,
            infinite=1,
            count=PAGE,
            start=offset,
            cc="us",
            l="english",
        ),
    )
    if not data["success"] or int(data["start"]) != offset:
        raise ValueError("Unexpected search page")
    keys = re.findall(r'data-ds-itemkey="([a-zA-Z_0-9]+)"', data["results_html"])
    ids = [int(k[4:]) for k in keys if re.fullmatch(r"App_\d+", k)]
    return dict(start=offset, total=int(data["total_count"]), ids=ids, nonapp=len(keys) - len(ids))


def items(client, ids):
    if not (1 <= len(ids) <= BATCH) or len(set(ids)) != len(ids):
        raise ValueError("Invalid batch")
    query = dict(
        ids=[{"appid": i} for i in ids],
        context=dict(language="english", country_code="US"),
        data_request=dict(
            include_tag_count=20,
            include_basic_info=True,
            include_full_description=True,
            include_release=True,
            include_reviews=True,
        ),
    )
    data = request(client, ITEMS, {"input_json": json.dumps(query, separators=(",", ":"))})
    results = {}
    for row in data["response"].get("store_items", []):
        app = row.get("appid", row.get("id"))
        if app not in ids or app in results or row.get("id") != app:
            raise ValueError("Store identity mismatch")
        results[app] = row
    return [results.get(i, {"id": i}) for i in ids]


def entry(item, patterns, asof):
    app = item["id"]
    if item.get("success") != 1 or not item.get("visible"):
        return {"app": app, "status": "unavailable"}
    if item.get("type") != 0 or item.get("item_type") != 0:
        return {"app": app, "status": "other"}
    released = item.get("release", {})
    stamp = released.get("steam_release_date")
    tags = item.get("tagids", [])
    status = "released"
    if not stamp or released.get("is_coming_soon") or stamp > asof:
        status = "unreleased"
    elif TAG not in tags:
        status = "unconfirmed"
    text = text_of(item)
    data = text.encode()
    cues = {}
    if status == "released":
        for key, pattern in patterns.items():
            if m := pattern.search(text):
                start = len(text[: m.start()].encode())
                cues[key] = [start, start + len(m[0].encode())]
    return dict(
        app=app,
        title=display(app, " ".join(item["name"].split())),
        status=status,
        release=stamp,
        early=bool(released.get("is_early_access")),
        tags=tags,
        reviews=item.get("reviews", {}).get("summary_filtered", {}).get("review_count"),
        nbytes=len(data),
        sha256=sha256(data).hexdigest(),
        cues=cues,
    )


def dump(path, obj):
    temp = path.with_suffix(".part")
    temp.write_text(
        json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8"
    )
    temp.replace(path)


def build(folder):
    folder.mkdir(exist_ok=True, parents=True)
    rules = settings()
    meta = folder / "receipt.json"
    params = dict(
        protocol=PROTOCOL,
        country="US",
        language="english",
        tag=TAG,
        page=PAGE,
        batch=BATCH,
        patterns=sha256((ROOT / "topics.json").read_bytes()).hexdigest(),
    )
    if not meta.exists():
        dump(meta, params | {"started": datetime.now(UTC).isoformat()})
    receipt = json.loads(meta.read_bytes())
    asof = datetime.fromisoformat(receipt.pop("started")).timestamp()
    if receipt != params:
        raise ValueError("Cannot mix discovery plans")
    pages = []
    with httpx.Client(
        timeout=22, trust_env=False, headers={"User-Agent": "FunAtlas/0.2 (bounded design catalog)"}
    ) as client:
        for number in range(MAX_PAGES):
            path = folder / f"page-{number:03}.json"
            if not path.exists():
                result = discover(client, number * PAGE)
                dump(path, result | {"fetched": datetime.now(UTC).isoformat()})
                time.sleep(1.35)
            page = json.loads(path.read_bytes())
            pages.append(page)
            print(number, page["total"], len(page["ids"]), flush=True)
            if (number + 1) * PAGE >= pages[0]["total"] or not page["ids"]:
                break
        apps = list(dict.fromkeys(app for p in pages for app in p["ids"]))
        for n in range(0, len(apps), BATCH):
            path = folder / f"batch-{n // BATCH:03}.json"
            ids = apps[n : n + BATCH]
            if not path.exists():
                data = items(client, ids)
                rows = [entry(item, rules, asof) for item in data]
                dump(path, {"fetched": datetime.now(UTC).isoformat(), "rows": rows})
                time.sleep(1.35)
            if [r["app"] for r in json.loads(path.read_bytes())["rows"]] != ids:
                raise ValueError("Cannot mix snapshots")
            print(f"metadata {n + len(ids)}/{len(apps)}", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--live", action="store_true", required=True, help="Use the public English Steam catalog"
    )
    p.add_argument("--out", required=True, type=Path)
    build(p.parse_args().out)
