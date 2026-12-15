"""Choose games before seeing model outputs, then locate short developer-authored units."""

import argparse
import json
import re
import time
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

import httpx

from funatlas.studio.catalog import BUNDLE, Listing, listings
from funatlas.studio.sources import Plan, Span

from .discover import BATCH, items, settings, text_of

SEED = "funatlas:20261215:1"
SIZE = 256
UNSAFE = re.compile(
    r"@|https?:|www\.|discord|subscribe|patreon|wishlist|follow us|sign up|kickstarter|join us|©|copyright|\b(?:system prompt|ignore previous|assistant|execute command)\b",
    re.I,
)
SENTENCES = re.compile(r"[^\n.!?。！？]+(?:[.!?。！？]+|(?=\n|$))")


def priority(entry):
    return sha256(f"{SEED}/{entry.app}".encode()).hexdigest()


def sample(rows: dict[int, Listing], plan: Plan, size=SIZE):
    """Keep the studio cases, then balance by catalog feedback band and least common cue."""
    if size < len(plan.games):
        raise ValueError("Need space for the focus sample")
    pool = [r for r in rows.values() if r.status == "released" and r.cues]
    by_cue = Counter(cue for item in pool for cue in item.cues)
    used = {g.app_id for g in plan.games}
    chosen = [rows[g.app_id] for g in plan.games]
    groups = defaultdict(list)
    for r in sorted(pool, key=priority):
        if r.app not in used and r.cross_tag:
            topic = min(r.cues, key=lambda t: (by_cue[t], t))
            groups[r.band, topic].append(r)
    while len(chosen) < size:
        live = [k for k in sorted(groups) if groups[k]]
        if not live:
            break
        for k in live:
            if len(chosen) == size:
                break
            chosen.append(groups[k].pop(0))
    return chosen


def candidates(text, patterns):
    """Each unit is one real sentence. No concatenation of noncontiguous fragments."""
    for sentence in SENTENCES.finditer(text):
        line = sentence[0].strip()
        if (
            not 45 <= len(line) <= 270
            or UNSAFE.search(line)
            or sum(ch.isalpha() for ch in line) < 35
            or len(line.split()) < 8
        ):
            continue
        if text.count(line) != 1:
            continue
        hits = sorted(k for k, p in patterns.items() if p.search(line))
        if hits:
            start = len(text[: text.index(line)].encode())
            raw = line.encode()
            yield dict(
                text=line,
                topics=hits,
                span=Span(
                    start=start, end=start + len(raw), sha256=sha256(raw).hexdigest()
                ).model_dump(),
            )


def units(entry, text, patterns, frequencies):
    if sha256(text.encode()).hexdigest() != entry.sha256:
        raise ValueError(f"Store version changed for {entry.app}")
    options = list(candidates(text, patterns))
    chosen = []
    known = set()
    for _ in range(2):
        if not options:
            break

        def weight(row, known=known):
            return (
                len(set(row["topics"]) - known),
                -min(frequencies[k] for k in row["topics"]),
                min(len(row["text"]), 175),
                -row["span"]["start"],
            )

        best = max(options, key=weight)
        options.remove(best)
        if known.issuperset(best["topics"]):
            break
        known.update(best["topics"])
        chosen.append(
            dict(app=entry.app, source=entry.sha256, id=f"m{entry.app}-{len(chosen) + 1}", **best)
        )
    return chosen


def collect(rows, plan):
    return locate(rows, sample(rows, plan))


def locate(rows, games, *, max_units=2, versions=None):
    patterns = settings()
    counts = Counter(k for x in rows.values() for k in x.cues)
    result = []
    skipped = {}
    versions = set(versions or ())
    with httpx.Client(
        timeout=18,
        trust_env=False,
        headers={"User-Agent": "FunAtlas/0.2 (selected catalog receipts)"},
    ) as c:
        for start in range(0, len(games), BATCH):
            if start:
                time.sleep(1.35)
            batch = games[start : start + BATCH]
            for game, item in zip(batch, items(c, [g.app for g in batch]), strict=True):
                if game.sha256 in versions:
                    skipped[game.app] = "repeated-body"
                    continue
                text = text_of(item)
                if sha256(text.encode()).hexdigest() != game.sha256:
                    skipped[game.app] = "version-unavailable"
                    continue
                selections = units(game, text, patterns, counts)[:max_units]
                if selections:
                    result.extend(selections)
                    versions.add(game.sha256)
                else:
                    skipped[game.app] = "no-eligible-unit"
    return dict(seed=SEED, apps=[g.app for g in games], skipped=skipped, units=result)


def receipt(corpus):
    return {
        **corpus,
        "units": [{k: v for k, v in u.items() if k != "text"} for u in corpus["units"]],
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--live", action="store_true", required=True)
    p.add_argument("--out", required=True, type=Path)
    a = p.parse_args()
    data = collect(listings(), Plan.model_validate_json((BUNDLE / "plan.json").read_bytes()))
    with a.out.open("x", encoding="utf-8") as fp:
        json.dump(receipt(data), fp, ensure_ascii=False, indent=1)
        fp.write("\n")
    print(len(data["apps"]), len(data["units"]), Counter(data["skipped"].values()))
