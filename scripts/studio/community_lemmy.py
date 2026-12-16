"""Search local, public Lemmy.World comments by unambiguous Steam game titles."""

import json
import re
from datetime import datetime
from urllib.parse import urlencode

from .community_http import Capture

# Specific names only. Exclude short ambiguous titles and label sequels separately.
APPS = (
    2379780,
    646570,
    2868840,
    1102190,
    2742830,
    861540,
    1970580,
    2427700,
    2179850,
    1404850,
    601840,
    1811990,
    1385380,
    998740,
    1265820,
    2084000,
    1076200,
    2356780,
    1135810,
    2400510,
    2026820,
    2097570,
    1075740,
    2784470,
    1142080,
    1108370,
    981430,
    1232580,
    1668690,
    266510,
    456670,
    1038370,
    2638050,
    3496890,
    1990110,
    1201540,
)

# Local search also returns hardware threads, genre lists and purchasing advice.
# Keep the title close to gameplay statements before selecting a shorter excerpt.
GAMEPLAY = re.compile(
    r"\b(?:ante|attacks?|block(?:s|ing)?|boss(?:es)?|cards?|chips|combos?|costs?|damage|"
    r"decks?|dice|difficulty|discards?|draw(?:s|ing)?|energy|enemies|enemy|hands?|health|"
    r"items?|jokers?|luck|mana|multipli\w*|poker|random\w*|relics?|rerolls?|rewards?|risk|"
    r"rng|rolls?|rounds?|scor\w*|shield|slots?|synerg\w*|turns?|unlock\w*|upgrades?)\b",
    re.I,
)
SENTENCES = re.compile(r"[^.!?\n]+(?:[.!?]+|$)")


def parse(body: bytes) -> dict:
    rows = json.loads(body)["comments"]
    posts = []
    for row in rows:
        c, topic, group, author = (row[k] for k in ("comment", "post", "community", "creator"))
        if (
            any(item["deleted"] for item in (c, topic, group, author))
            or any(item["removed"] for item in (c, topic, group))
            or group["visibility"] != "Public"
            or group.get("hidden")
            or topic["nsfw"]
            or group["nsfw"]
            or author["bot_account"]
            or not (group["local"] and c["local"])
            or c["ap_id"] != f"https://lemmy.world/comment/{c['id']}"
            or c["post_id"] != topic["id"]
        ):
            continue
        text = re.sub(r"(?m)^\s*>.*$", "", c["content"]).strip()
        posts.append(
            dict(
                id=str(c["id"]),
                thread=str(topic["id"]),
                text=text,
                date=datetime.fromisoformat(c["published"]).date().isoformat(),
            )
        )
    return {"received": len(rows), "posts": posts}


def title_match(text: str, title: str, titles: list[str]) -> bool:
    # A comparison of several games cannot be attributed from a search match alone.
    if re.search(re.escape(title) + r"\s+(?:II|III|\d+)\b", text, flags=re.I):
        return False
    # A purchase "2 weeks ago" does not identify the second game.
    if title[-1:].isdigit() and re.search(
        re.escape(title) + r"\s+(?:hours?|days?|weeks?|months?|years?)\b", text, re.I
    ):
        return False
    found = []
    for candidate in sorted(titles, key=len, reverse=True):
        pattern = r"(?<!\w)" + re.escape(candidate) + r"(?!\w)"
        text, n = re.subn(pattern, " ", text, flags=re.I)
        if n:
            found.append(candidate)
    return found == [title]


def scoped_window(text: str, title: str, titles: list[str]) -> str:
    """Select adjacent sentences with an explicit title and at least two gameplay terms."""
    if not title_match(text, title, titles):
        return ""
    best = ""
    score = 1
    for line in text.splitlines():
        if title.casefold() not in line.casefold() or "steam deck" in line.casefold():
            continue
        sentences = list(SENTENCES.finditer(line))
        for i, start in enumerate(sentences):
            # A preceding list can describe unrelated games. Start at the named game.
            if title.casefold() not in start.group().casefold():
                continue
            for end in sentences[i : i + 2]:
                part = line[start.start() : end.end()].strip()
                if not 65 <= len(part) <= 545:
                    continue
                count = len(set(GAMEPLAY.findall(part.lower())))
                if count > score:
                    best, score = part, count
    return best


def collect(capture: Capture, catalog: dict[int, str], pages: int) -> list[dict]:
    titles = [catalog[app] for app in APPS]
    output = []
    for app in APPS:
        for page in range(1, pages + 1):
            query = urlencode(
                dict(
                    q=catalog[app],
                    type_="Comments",
                    sort="TopAll",
                    listing_type="Local",
                    limit=50,
                    page=page,
                )
            )
            data = capture.page("https://lemmy.world/api/v3/search?" + query, parse)
            if not data or data["status"] != 200:
                break
            capture.metrics["titles_tried"] += int(page == 1)
            capture.metrics["query_pages"] += 1
            capture.metrics["comments_returned"] += data["received"]
            capture.metrics["local_public"] += len(data["posts"])
            for p in data["posts"]:
                window = scoped_window(p["text"], catalog[app], titles)
                if window:
                    output.append(
                        {
                            **p,
                            "text": window,
                            "app": app,
                            "source": "lemmy",
                            "fetched": data["fetched"],
                            "project_version": "unverified",
                        }
                    )
            if capture.client:
                print("lemmy", app, page, data["received"], len(data["posts"]), flush=True)
            if data["received"] < 50:
                break
    return output
