"""Compare Steam context against the matched article before extracting a rule."""

import argparse
import json
import re
import unicodedata
from collections import Counter
from hashlib import sha256
from html import unescape
from itertools import batched
from pathlib import Path
from typing import Any

import httpx

from funatlas.studio.wiki import CUTOFF

from .casual_catalog_api import ITEMS, Client, encode, items_request

RECEIPTS = Path("eval/v04/wiki/context.jsonl")
ACCEPT = {"developer", "reviewed"}
HOLD = {"identity_conflict", "edition_uncertain", "pending_context"}


def select(response: dict[str, Any]) -> dict[str, Any]:
    """No account IDs, images or user-generated content."""
    rows = []
    for item in response["store_items"]:
        info = item.get("basic_info", {})
        rows.append(
            {
                "app": item["appid"],
                "name": item["name"],
                "desc": info.get("short_description", ""),
                "dev": [d.get("name") for d in info.get("developers", [])],
                "pub": [d.get("name") for d in info.get("publishers", [])],
                "success": item.get("success"),
                "release": item.get("release", {}).get("steam_release_date"),
            }
        )
    return {"rows": rows}


def metadata(directory: Path, apps: list[int], *, live: bool = False) -> dict[int, dict[str, Any]]:
    with httpx.Client(timeout=35, trust_env=False) as http:
        client = Client(directory, http if live else None, limit=12)
        records = {}
        for group in batched(apps, 35):
            params = items_request(list(group))
            params["data_request"] = {"include_basic_info": True, "include_release": True}
            page = client.read(ITEMS, params, select)
            if {r["app"] for r in page["rows"]} != set(group) or len(page["rows"]) != len(group):
                raise ValueError("Missing or duplicated Steam context")
            for row in page["rows"]:
                if row["success"] != 1 or not row["name"] or not row["release"]:
                    raise ValueError("Incomplete Steam identity")
                records[row["app"]] = row
    return records


def developers(html: str) -> str:
    """Read only the developer field. A failed parse never counts as a match."""

    def plain(text: str) -> str:
        visible = re.sub(r"<(?:style|sup)\b[^>]*>.*?</(?:style|sup)>", "", text, flags=re.S)
        return " ".join(unescape(re.sub("<[^>]*>", " ", visible)).split())

    cells = re.findall(
        r'<th[^>]*class="infobox-label"[^>]*>(.*?)</th>\s*<td[^>]*>(.*?)</td>', html, re.S
    )
    return next((plain(v) for k, v in cells if plain(k).lower() in {"developer", "developers"}), "")


def developer_match(names: list[str], wiki: str) -> bool:
    def normalize(value: str) -> str:
        return "".join(
            c for c in unicodedata.normalize("NFD", unescape(value).casefold()) if c.isalnum()
        )

    credit = normalize(wiki)
    return any(len(name) >= 4 and name in credit for name in map(normalize, names))


def proposal(
    *,
    app: int,
    game: str,
    qid: str,
    revision: int,
    html: str,
    has_passage: bool,
    store: dict[str, Any],
    prior: dict[str, Any] | None,
) -> dict[str, Any]:
    """Keep review judgments only when both underlying records are unchanged."""
    credit = developers(html)
    result: dict[str, Any] = {
        "app": app,
        "game": game,
        "qid": qid,
        "revision": revision,
        "store_sha256": sha256(encode(store)).hexdigest(),
        "developer_sha256": sha256(credit.encode()).hexdigest(),
    }
    if store["app"] != app or store["name"] != game or store["release"] > CUTOFF.timestamp():
        status = "pending_context"
        reason = "Check the listing name and release date before accepting the article."
    elif not has_passage:
        status = "no_passage"
        reason = "The metadata was retrieved but no passage passed section and text checks."
    elif prior and any(prior.get(k) != v for k, v in result.items()):
        status = "pending_context"
        reason = "An existing record changed. Review the new title, revision and credits."
    elif prior and prior["outcome"] in HOLD | {"reviewed"}:
        status, reason = prior["outcome"], prior["reason"]
    elif developer_match(store["dev"], credit):
        status = "developer"
        reason = "The store developer name matches the article developer field after normalization."
    else:
        status = "pending_context"
        reason = "Compare developer, publisher, gameplay, release date and edition."
    return {**result, "outcome": status, "reason": reason}


def receipts() -> dict[int, dict[str, Any]]:
    rows = [json.loads(line) for line in RECEIPTS.read_bytes().splitlines()]
    records = {r["app"]: r for r in rows}
    if len(rows) != len(records) or any(
        set(r)
        != {
            "app",
            "game",
            "qid",
            "revision",
            "store_sha256",
            "developer_sha256",
            "outcome",
            "reason",
        }
        or not re.fullmatch(r"Q[1-9][0-9]*", r["qid"])
        or not all(
            re.fullmatch("[a-f0-9]{64}", r[key]) for key in ("developer_sha256", "store_sha256")
        )
        or r["outcome"] not in ACCEPT | HOLD | {"no_passage"}
        or not r["reason"]
        for r in rows
    ):
        raise ValueError("Invalid context ledger")
    return records


def outcome(entry: dict[str, Any] | None, name: str, qid: str, revision: int, html: str) -> str:
    if not entry or (entry["game"], entry["qid"], entry["revision"]) != (name, qid, revision):
        return "pending_context"
    if entry["developer_sha256"] != sha256(developers(html).encode()).hexdigest():
        return "pending_context"
    status = str(entry["outcome"])
    return (
        "attributed"
        if status in ACCEPT
        else "pending_context"
        if status == "no_passage"
        else status
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private", type=Path, default=Path(".cache/v04/wiki/valve"))
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    items = receipts()
    records = metadata(args.private, list(items), live=args.live)
    for app, data in records.items():
        if sha256(encode(data)).hexdigest() != items[app]["store_sha256"]:
            raise ValueError(f"Store context changed for {app}. Review this match again.")
    print(len(items), dict(Counter(r["outcome"] for r in items.values())))


if __name__ == "__main__":
    main()
