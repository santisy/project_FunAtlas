"""Prepare only the public projection. Source text and catalog values stay inert."""

import base64
import gzip
import io
import json
import re
from collections.abc import Iterable
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit

from funatlas.studio import snapshot
from funatlas.studio.genres import LABELS

from .. import snapshot_tables
from ..isolation import ROOT
from ..package import BLOCK

WEB = Path(__file__).parent
FILENAME = "FunAtlas-v0.5-explorer.html"
SOURCE_HOSTS = {
    "api.steampowered.com",
    "store.steampowered.com",
    "itch.io",
    "lemmy.world",
    "en.wikipedia.org",
    "www.wikidata.org",
    "creativecommons.org",
}
BRIEF_FIELDS = (
    "key",
    "game",
    "app",
    "source",
    "statement",
    "limit",
    "url",
    "recorded",
    "version",
    "digest",
    "span",
    "snapshot_check",
    "highlight",
    "wiki",
)
BRIEF_FORMAT = "funatlas-maker-brief-1"
MAX_RECORDS = 8
MAX_TEXT = 500
MAX_BYTES = 256 * 1024


def require(test: object) -> None:
    if not test:
        raise ValueError("Evidence desk consistency check failed")


def check_link(url: str) -> None:
    parsed = urlsplit(url)
    require(
        parsed.scheme == "https"
        and parsed.netloc in SOURCE_HOSTS
        and url.startswith(f"https://{parsed.netloc}/")
        and not re.search(r"[\s\\\x00-\x1f\x7f]", url)
    )


def rows(raw: bytes) -> Iterable[dict]:
    for item in map(json.loads, io.BytesIO(raw)):
        if "store" in item:
            check_link(item["store"])
        if "url" in item:
            check_link(item["url"])
        wiki = item.get("wiki")
        if wiki:
            for url in (wiki["url"], wiki["history"], wiki["identity"]["url"], wiki["license_url"]):
                check_link(url)
        yield item


def dataset() -> dict:
    bundle = snapshot.load()
    files = snapshot_tables.project(bundle)
    data = {
        "version": json.loads(files["version.json"]),
        "groups": LABELS,
        "games": list(rows(files["games.jsonl"])),
        "evidence": list(rows(files["evidence.jsonl"])),
        "contrasts": [view.model_dump(mode="json") for view in bundle.pack.views],
        "notice": files["wiki-notice.md"].decode(),
        "brief": dict(fields=BRIEF_FIELDS, format=BRIEF_FORMAT, max=MAX_RECORDS, length=MAX_TEXT),
    }
    keys = {r["key"]: r["app"] for r in data["evidence"]}
    for view in data["contrasts"]:
        a, b = view["positive"], view["negative"]
        require(a != b and keys[a] == keys[b])
    return data


def b64(blob: bytes) -> str:
    return base64.b64encode(blob).decode("ascii")


def render(data: dict) -> bytes:
    script = (WEB / "desk.js").read_text()
    style = (WEB / "desk.css").read_text()
    layout = (WEB / "index.html").read_text()
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    require(not BLOCK.search(blob))
    values = {
        "JS_HASH": b64(sha256(script.encode()).digest()),
        "CSS_HASH": b64(sha256(style.encode()).digest()),
        "JS": script,
        "CSS": style,
        "LOGO": b64((ROOT / "brand/funatlas.svg").read_bytes()),
        "ART": b64((ROOT / "brand/data-illustrations.png").read_bytes()),
        "DATA": b64(gzip.compress(blob.encode(), compresslevel=5, mtime=0)),
    }
    tokens = re.compile(r"__([A-Z_]+)__")
    require(set(tokens.findall(layout)) == values.keys())
    document = tokens.sub(lambda m: values[m[1]], layout)
    require(not BLOCK.search(document))
    return document.encode()


def unique(pairs: list[tuple[str, object]]) -> dict:
    result = dict(pairs)
    require(len(result) == len(pairs))
    return result


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()


def verify(raw: bytes, data: dict) -> int:
    """Only authenticate the references against the trusted build. A maker's text is unverified."""
    require(0 < len(raw) <= MAX_BYTES)
    document = json.loads(raw.decode(), object_pairs_hook=unique)
    fields = {"format", "dataset", "maker", "references"}
    require(isinstance(document, dict) and set(document) in (fields, fields | {"wiki_notice"}))
    require(
        document["format"] == BRIEF_FORMAT and document["dataset"] == data["version"]["dataset"]
    )
    maker = document["maker"]
    require(isinstance(maker, dict) and set(maker) == {"question", "constraint"})
    for value in maker.values():
        require(isinstance(value, str) and len(value) <= MAX_TEXT)
        require(not re.search(r"[\x00-\x08\x0b-\x1f\x7f\ud800-\udfff]", value))
    refs = document["references"]
    require(isinstance(refs, list) and 1 <= len(refs) <= MAX_RECORDS)
    lookup = {row["key"]: row for row in data["evidence"]}
    seen = set()
    for ref in refs:
        require(isinstance(ref, dict))
        key = ref.get("key")
        require(isinstance(key, str) and key not in seen and key in lookup)
        seen.add(key)
        original = lookup[key]
        expected = {k: original[k] for k in BRIEF_FIELDS if k in original}
        require(canonical(ref) == canonical(expected))
    if any(row.get("wiki") for row in refs):
        require(document.get("wiki_notice") == data["notice"])
    else:
        require("wiki_notice" not in document)
    return len(seen)
