"""Construct safe contiguous source windows and map normalized witnesses back to UTF-8."""

from __future__ import annotations

import re
from collections import Counter
from hashlib import sha256

from research.data_recovery.news_inventory import safe
from research.design_knowledge import passages
from research.design_knowledge.audit import library

from .common import HERE, PILOT, WORK, check, digest, fingerprint, read, save, seal, sort_key

FRAME = WORK / "windows.json"
STUDY = WORK / "selection.json"
# Remove only formatting tags. Never splice over a removed unsafe sentence.
FORMAT = re.compile(
    r"\[/?(?:b|i|u|em|strong|h[1-6]|[ou]?list|olist|\*|strike|color(?:=[#a-z0-9]+)?)\]"
    r"|</?(?:b|i|u|em|strong|p|li|[ou]l|br|h[1-6])\s*/?>",
    re.I,
)
BREAK = re.compile(r"[\r\n]+|(?<=[.!?])\s+|\[/?(?:\*|list|olist|h[1-6])\]", re.I)
ZONES = ("before", "span", "after")


def normalize(text):
    """Return displayed characters and their original character positions."""
    chars, positions = [], []
    last = 0
    for match in FORMAT.finditer(text):
        for i in range(last, match.start()):
            positions.append(i)
        positions.append(match.start())
        last = match.end()
    positions.extend(range(last, len(text)))
    mapping = []
    prev = " "
    for pos in positions:
        c = text[pos]
        if c.isspace() or c in "[<":
            c = " " if c.isspace() or FORMAT.match(text, pos) else c
        if not (prev == " " and c == " "):
            chars.append(c)
            mapping.append(pos)
        prev = c
    if chars and chars[-1] == " ":
        chars.pop()
        mapping.pop()
    return "".join(chars), mapping


def visible(text):
    return normalize(text)[0]


def adjacent(text, left):
    """Shorten at a sentence or list boundary until the entire remaining piece is safe."""
    choices = [text]
    for m in BREAK.finditer(text):
        choices.append(text[m.end() :] if left else text[: m.start()])
    for part in sorted(choices, key=len, reverse=True):
        if safe(visible(part)):
            return part
    return ""


def prepare(parts, start):
    left, core, right = parts
    left, right = adjacent(left, True), adjacent(right, False)
    if not 10 <= len(visible(core)) <= 1600:
        return None
    row = dict(zip(ZONES, [left, core, right], strict=True))
    shown = [visible(s) for s in row.values()]
    if not all(map(safe, [*shown, " ".join(shown)])):
        return None
    return dict(raw=row, start=start - len(left.encode()))


def view(row, mode):
    check(mode in {"span", "window"}, "Invalid extraction view")
    return {
        k: visible(row["raw"][k])
        for k in ZONES
        if (mode == "window" or k == "span") and visible(row["raw"][k])
    }


def locate(row, mode, field, words):
    """No fuzzy match. The witness must appear exactly once in the named visible region."""
    check(type(field) is str and field in view(row, mode), "Invisible region")
    check(type(words) is str and words.strip() == words and 6 <= len(words) <= 220, "Bad quote")
    region = row["raw"][field]
    text, mapping = normalize(region)
    pos = text.find(words)
    check(pos >= 0 and text.find(words, pos + 1) < 0, "Missing or ambiguous witness")
    start, end = mapping[pos], mapping[pos + len(words) - 1] + 1
    quote = region[start:end]
    check(visible(quote) == words, "Witness did not round-trip")
    offset = row["start"] + sum(len(row["raw"][z].encode()) for z in ZONES[: ZONES.index(field)])
    begin = offset + len(region[:start].encode())
    return dict(
        zone=field,
        start=begin,
        end=begin + len(quote.encode()),
        sha256=sha256(quote.encode()).hexdigest(),
    )


def earlier(pack):
    keys = set(passages.grade(pack))
    keys.update(
        line.split("\t")[0] for line in (PILOT / "readings.tsv").read_text().splitlines()[1:]
    )
    keys.update(
        k for group in read(PILOT / "decisions.json") for k in group["sources"] if k in pack.notes
    )
    return {pack.apps[k] for k in keys}


def draw(pool, targets=(("cue", 240), ("other", 120))):
    used, selected = set(), {}
    for label, limit in targets:
        n = 0
        for k in sorted(pool, key=lambda key: sort_key("source", key)):
            row = pool[k]
            if row["stratum"] == label and row["app"] not in used:
                selected[k] = row
                used.add(row["app"])
                n += 1
                if n == limit:
                    break
    return selected


def blind_keys(selected, size=48):
    checks = []
    for group in ("cue", "other"):
        candidates = [k for k, v in selected.items() if v["stratum"] == group]
        checks += sorted(candidates, key=lambda k: sort_key("source-audit", k))[:size]
    return sorted(checks, key=lambda k: sort_key("blind-read", k))


def sample(pack):
    used = earlier(pack)
    dev = passages.grade(pack)
    counts = Counter(announcements=len(pack.changes), pilot_titles=len(used))
    pool, calibration = {}, {}
    for key, parts in passages.frames(pack):
        counts["verified"] += 1
        app = pack.apps[key]
        if app in used:
            counts["excluded_pilot"] += 1
            if key not in dev:
                continue
        row = prepare(parts, pack.notes[key].span.start)
        if not row or not safe(pack.notes[key].statement):
            counts["dev_excluded" if key in dev else "screened_out"] += 1
            continue
        row.update(app=app, note=pack.notes[key].statement, document=pack.notes[key].digest)
        if key in dev:
            calibration[key] = {**row, "stratum": "dev"}
            continue
        group = (
            "cue" if passages.PURPOSE.search(" ".join(view(row, "window").values())) else "other"
        )
        pool[key] = {**row, "stratum": group}
        counts["eligible_" + group] += 1
    selected = draw(pool)
    counts.update("selected_" + x["stratum"] for x in selected.values())
    counts["eligible_titles"] = len({x["app"] for x in pool.values()})
    counts["dev"] = len(calibration)
    check(used.isdisjoint({x["app"] for x in selected.values()}), "Pilot game reused")
    return calibration | selected, {
        "counts": dict(counts),
        "study": sorted(selected),
        "dev": sorted(calibration),
        "audit": blind_keys(selected),
    }


def main():
    seal(
        "03-before-sources",
        tasks=fingerprint(WORK / "briefs.json"),
        sampler=fingerprint(HERE / "frame.py"),
    )
    windows, selection = sample(library())
    save(FRAME, windows)
    save(STUDY, selection)
    print(selection["counts"], "Audit", len(selection["audit"]))
    print("Source frame", seal("04-sources", windows=digest(windows), sampling=digest(selection)))


if __name__ == "__main__":
    main()
