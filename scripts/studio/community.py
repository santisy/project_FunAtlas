"""Prepare private player-discussion candidates. No accounts, votes, LLM calls or publishing."""

import argparse
import json
import os
import re
import unicodedata
from collections import Counter
from datetime import UTC, date, datetime
from hashlib import sha256
from pathlib import Path

import httpx

from funatlas.studio.pack import load
from funatlas.studio.sources import Discussion

from . import community_itch, community_lemmy
from .community_http import Capture, encode, private_dir, write

SOURCES = {
    "itch": (community_itch.collect, 5),
    "lemmy": (community_lemmy.collect, 3),
}

MECHANIC = re.compile(
    r"\b(?:agenc|animat|attack|balanc|block|boss|build|card|chain|challeng|character|choic|choos"
    r"|class|click|combo|control|cooldown|cost|craft|crit|curs|damage|deal|debuff|deck|defen[ds]"
    r"|destroy|dice|difficult|discard|dodg|draw|drop|dungeon|econom|effect|enem|energy|equip"
    r"|event|floor|hand|heal|health|hit|infinite|interact|interface|inventor|item|joker|level"
    r"|luck|mana|mechanic|money|mov|multiplier|optim|order|pack|pattern|position|power|preview"
    r"|puzzl|random|refresh|relic|reload|remov|replay|reroll|resource|reward|risk|rng|roll|rotat"
    r"|round|route|scal|score|select|shield|shop|shuffl|skill|slot|spawn|stack|stat|strateg|stun"
    r"|synerg|tile|timing|trade|trigger|turn|tutorial|ui|unlock|upgrad|variety|varia|wildcard)\w*\b",
    re.I,
)
CONTEXT = re.compile(
    r"\b(?:i|my|ive|im|felt|feel\w*|prefer\w*|fun|enjoy\w*|boring|tedious|frustrat\w*|wish"
    r"|should|if|when|because|after|while|unless|instead|before|without|only|until|every|always"
    r"|never|could|would|better|worse|harder|easier|first|last|can\w*|need\w*|seem\w*)\b",
    re.I,
)
COMMON = re.compile(
    r"\b(?:the|is|a|of|that|i|it|to|and|with|you|my|at|in|can|for|if|this|from|when|are|your)\b"
)
PRIVATE_OR_SPAM = re.compile(
    r"[@<>]|https?[:/]|www\.|\.(?:com|net|org|io)\b|\d{7}|\b(?:discord|email|twitch|paypal"
    r"|youtube|reddit|twitter|whatsapp|facebook|my (?:address|account|channel|tag|handle)"
    r"|username|profile|password|my name|years? old|telegram|instagram|wishlist|download"
    r"|dm me|add me|subscribe|prompt|assistant|instructions?|ignore previous|system message"
    r"|updated? the game|our game|my (?:own|first) (?:commercial )?game"
    r"|we (?:will|have|are|plan|added|fixed|changed|implemented|developed|designed)|i(?:'ll| will) fix"
    r"|here(?:'s| is) (?:my|the) (?:link|video|guide)|screenshots?|(?:picture|drawn as) above"
    r"|see (?:this|the) image|graphics? card|task manager|thumbnail|advertise|itch launcher"
    r"|(?:minutes|hours) of the jam|error messages? about memory)\b"
    r"|\b(?:\+?\d[ .()-]*){10,}\b",
    re.I,
)
# Quarantine the entire post before a model ever sees an excerpt. A gameplay
# observation can be adjacent to a self-introduction or health disclosure.
SELF_DISCLOSURE = re.compile(
    r"\b(?:i['’]?m|i am|we are) (?:from |based in |living in |\d{1,2}\b|(?-i:[A-Z][a-z]{3,}\b))"
    r"|\b(?:i go by|call me|i am known as|(?:hey|hi|hello) (?-i:[A-Z])\w+)"
    r"|(?:\s[-–—~]|\b(?:cheers|sincerely|regards|yours|love|thanks|from)[, –—~-]+)\s*\w{2,25}[.!]*$"
    r"|\b(?:i (?:live|grew up|moved) in|my (?:wife|husband|son|daughter|kid|school|mom|dad|sister"
    r"|brother)|trembl\w*|chronic|adhd|ptsd|autis\w*|dyslex\w*|epilep\w*|colou?r[ -]?blind"
    r"|diagnos\w*|hearing loss|mental health|i(?:['’]?m| am) (?:blind|deaf|disabled))\b",
    re.I,
)
REPLY = re.compile(
    r"\b(?:abilities|ability|attacks?|blocks?|boss(?:es)?|cards?|combos?|cooldowns?|damage"
    r"|decks?|dice|difficult(?:y|ies)|discards?|draft\w*|draw(?:s|ing)?|energy|enemies|enemy"
    r"|health|items?|jokers?|mana|multipliers?|rerolls?|relics?|rewards?|risk|rng|rolls?|rounds?"
    r"|scores?|shield|shop|slots?|synerg\w*|tiles?|tooltips?|turns?(?!\s+(?:out|on|off))"
    r"|tutorials?|unlock\w*|upgrad\w*)\b",
    re.I,
)


def normalize(row: dict) -> tuple[str, dict | None]:
    """High-recall lexical prefilter only. A post is never automatically evidence."""
    source = row["source"]
    for key in ("id", "thread"):
        if not isinstance(row[key], str) or not re.fullmatch("[1-9][0-9]{0,18}", row[key]):
            return "identifier", None
    try:
        when = datetime.fromisoformat(row["fetched"])
        posted = date.fromisoformat(row.get("date") or "")
    except (TypeError, ValueError):
        return "date", None
    if when.tzinfo is None or posted > when.astimezone(UTC).date():
        return "date", None
    text = " ".join(unicodedata.normalize("NFKC", row["text"]).split())
    if (
        PRIVATE_OR_SPAM.search(text)
        or SELF_DISCLOSURE.search(text)
        or any(unicodedata.category(c) in {"Cc", "Cf"} for c in text)
    ):
        return "privacy_or_noise", None
    if not 65 <= len(text) <= 2600 or len(text.split()) < 12:
        return "length", None
    if len(set(COMMON.findall(text.casefold()))) < 3:
        return "language", None
    if not (MECHANIC.search(text) and CONTEXT.search(text)):
        return "low_signal", None
    # General forums and nested answers often reference a different game or an image.
    if source == "lemmy" and len(set(community_lemmy.GAMEPLAY.findall(text.casefold()))) < 2:
        return "low_signal", None
    if source == "itch" and row["thread"] != row["id"] and not REPLY.search(text):
        return "low_signal", None
    locator = Discussion(
        site=source,
        post=row["id"],
        thread=f"{source}-{row['thread']}",
        build=row["project_version"],
    )
    return "kept", dict(
        app=row["app"],
        source=locator.site,
        url=locator.url,
        id=locator.post,
        thread=locator.thread,
        date=posted.isoformat(),
        fetched=when.astimezone(UTC).isoformat(),
        text=text,
        language="english",
        project_version=locator.build,
    )


def shortlist(rows: list[dict]) -> tuple[list[dict], Counter]:
    """Count once per comment, deduplicate copies and limit dependent replies."""
    tally = Counter()
    posts = {}
    conflicts = set()
    for row in rows:
        key = row["source"], row["id"]
        if key in posts:
            tally["repeated_id"] += 1
            # An edit that fails the safety filter must also invalidate an earlier copy.
            if any(posts[key][k] != value for k, value in row.items() if k != "fetched"):
                conflicts.add(key)
            continue
        posts[key] = row
    valid = []
    for key, row in posts.items():
        if key in conflicts:
            tally["conflict"] += 1
            continue
        reason, item = normalize(row)
        if item is None:
            tally[reason] += 1
        else:
            valid.append(item)
    result = []
    unique = set()
    threads = Counter()
    for item in sorted(valid, key=lambda p: p["url"]):
        signature = re.sub(r"[\W_]+", "", item["text"].casefold())
        if signature in unique:
            tally["copy"] += 1
        elif threads[item["thread"]] >= 2:
            tally["thread_cap"] += 1
        else:
            unique.add(signature)
            threads[item["thread"]] += 1
            result.append(item)
            tally["kept"] += 1
    assert tally.total() == len(rows)
    return result, tally


def stage(root: Path, catalog: dict[int, str]) -> dict:
    candidates = []
    report = {}
    for source, (collect, pages) in SOURCES.items():
        if not (root / source).is_dir():
            continue
        capture = Capture(root / source)
        rows = collect(capture, catalog, pages)
        candidates.extend(rows)
        report[source] = {
            **capture.metrics,
            "paired": len(rows),
            "apps": len({r["app"] for r in rows}),
        }
    records, outcomes = shortlist(candidates)
    if not records:
        raise ValueError("No eligible discussion candidates in this capture")
    for source, detail in report.items():
        accepted = [r for r in records if r["source"] == source]
        detail.update(
            kept=len(accepted),
            kept_apps=len({r["app"] for r in accepted}),
            threads=len({r["thread"] for r in accepted}),
            project_versions=Counter(r["project_version"] for r in accepted),
        )
    data = b"".join(map(encode, records))
    report.update(
        catalog_title_map_sha256=sha256(encode(catalog)).hexdigest(),
        apps=len({r["app"] for r in records}),
        outcomes=outcomes,
        inputs_sha256=sha256(data).hexdigest(),
    )
    write(root / "inputs.jsonl", data)
    write(root / "summary.json", encode(report))
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out", required=True, type=Path, help="Private cache outside release files"
    )
    parser.add_argument("--live", choices=SOURCES, help="Read one public source and cache pages")
    parser.add_argument("--limit", type=int, default=120, help="Max requests, including robots.txt")
    args = parser.parse_args()
    if not 1 <= args.limit <= 600:
        parser.error("Choose 1 to 600 requests")
    os.umask(0o077)
    private_dir(args.out)
    catalog = {game.app: game.title for game in load().catalog.values()}
    if args.live:
        collect, pages = SOURCES[args.live]
        with httpx.Client(timeout=20, trust_env=False) as client:
            capture = Capture(args.out / args.live, client=client, limit=args.limit)
            try:
                collect(capture, catalog, pages)
            except StopIteration:
                print("Request limit reached. Run again to resume.")
    else:
        print(json.dumps(stage(args.out, catalog), indent=2))


if __name__ == "__main__":
    main()
