"""Identify eligible pairs of old and disjoint passages without reading any outcomes."""

from __future__ import annotations

import re
import unicodedata
from collections import Counter, defaultdict
from contextlib import closing
from hashlib import sha256
from pathlib import Path

from scripts.studio.field.capture import STREAMS
from scripts.studio.field.pagination_frame import archive_path
from scripts.studio.field.selection import clean_key, windows

from ..common import HERE, WORK, check, digest, read, save
from ..formatting.privacy import hold
from ..integrity import match
from ..lab.library import Released
from ..links.support import expose

SOURCE = Path(__file__).parent
DATA = HERE / "evidence"
TEMP = WORK / "review_context"
FRAME = TEMP / "segments.json"
SKIP = re.compile(
    r"[\[\]{}<>/\\@#\x00-\x1f\x7f]|(?:\d[\s.()\-]*){6,}|[A-Za-z]{2,}\d{3}|"
    r"\b(?:me|find|contact|follow|post|dm) (?:at|via|on)\b|\b(?:"
    r"reddit|contact me|my name|friend code|dms?|whats?app|join me|reply to|"
    r"patreon|discord|thank|supporter|reviewer|e-?mail|phone|testers?|staff|"
    r"username|screen name|profile|live ?stream|youtub\w*|address|link|"
    r"sincerely|yours|password|keys?|subscri\w+|skype|messenger|"
    r"click here|execute|prompt|output|instruction\w*|ignore|disregard|"
    r"suicide|sexual|porn\w*|hentai|nude\w*|abuse\w*|minor[s]?)\b|"
    r"感谢|谢谢|微博|微信|群聊|QQ群|昵称|网友|关注我|私信|地址|链接|公众号|指令|账号|加我|未成年|色情|自杀|傻逼|操你|辱骂",
    re.I,
)


def visible(text):
    normalized = unicodedata.normalize("NFKC", text)
    for version in (text, normalized):
        if (
            not 16 <= len(version) <= 545
            or hold(version)
            or SKIP.search(version)
            or not expose(version)
        ):
            return False
    return True


def identity(text, start):
    data = text.encode()
    return dict(start=start, end=start + len(data), sha256=sha256(data).hexdigest())


def eligible(archive, entries, blocked, language):
    """Use byte offsets throughout, including when a candidate crosses Chinese characters."""
    rows = []
    lefts = set()
    p = archive.encode()
    for key, span in entries:
        s = p[span.start : span.end].decode()
        check(identity(s, span.start) == span.model_dump(), "Original lost")
        if visible(s):
            lefts.add(key)
            rows.append(dict(anchor=key, span=span.model_dump(), text=s))
    if not lefts:
        return [], "blocked_core"
    more = {}
    for index, s in windows(archive, patch=False, chinese=language == "schinese"):
        start = len(archive[:index].encode())
        span = identity(s, start)
        if any(start < b.end and b.start < span["end"] for _, b in entries):
            continue
        token = clean_key(s)
        if not token or token in blocked or token in more or not visible(s):
            continue
        check(p[span["start"] : span["end"]].decode() == s, "Segment drift")
        more[token] = dict(anchor=None, span=span, text=s)
    return (rows + list(more.values()), "eligible") if more else ([], "no_other")


def inventory(book):
    sheet = read(DATA / "link-grades.json")
    target = {k for row in sheet.values() for k in row["codes"]}
    check(len(target) == 1678, "Unexpected census")
    wanted = defaultdict(lambda: defaultdict(list))
    dropped = Counter()
    languages = {}
    all_docs = defaultdict(list)
    for key, note in book.pack.notes.items():
        src = book.pack.sources[note.source]
        app = book.pack.apps[key]
        all_docs[app, note.digest].append((key, note.span))
        if key in target:
            if src.channel != "review":
                dropped[src.channel] += 1
                continue
            wanted[app][note.digest].append(key)
            languages[app, note.digest] = src.language
    found = {}
    originals = set()
    for app in sorted(wanted):
        for stream in STREAMS:
            if stream == "patch":
                continue
            path = archive_path(app) / (stream + ".json")
            if not path.exists():
                continue
            check(path.is_file() and not path.is_symlink(), "Missing source file")
            page = read(path)
            check(page["app"] == app and page["stream"] == stream, "Invalid source index")
            for row in page["records"]:
                blob = row["text"].encode()
                h = sha256(blob).hexdigest()
                if h not in wanted[app] or (app, h) in found:
                    continue
                for key, span in all_docs[app, h]:
                    n = book.pack.notes[key]
                    check(match(book.pack.sources[n.source], n, blob), "Changed source")
                    originals.add(clean_key(blob[span.start : span.end].decode()))
                found[app, h] = row["text"]
    check(len(found) == sum(map(len, wanted.values())), "Missing review")
    index = {}
    counts = Counter()
    apps = set()
    for app, h in sorted(found):
        short = all_docs[app, h]
        if set(k for k, _ in short) != set(wanted[app][h]):
            counts["other_anchors"] += 1
            continue
        segments, state = eligible(found[app, h], short, originals, languages[app, h])
        counts[state] += 1
        if segments:
            apps.add(app)
            for r in segments:
                key = digest([app, h, r["span"]])
                check(key not in index, "Non-unique segment")
                index[key] = dict(app=app, document=h, language=languages[app, h], **r)
    counts["documents"] = len(found)
    counts["titles"] = len(apps)
    counts["rules"] = sum(r["app"] in apps for r in sheet.values())
    counts["players"] = len(target)
    counts["other_channels"] = sum(dropped.values())
    counts["eligible_originals"] = sum(bool(v["anchor"]) for v in index.values())
    counts["other_passages"] = len(index) - counts["eligible_originals"]
    counts["multi_anchor"] = sum(len(x) > 1 for d in wanted.values() for x in d.values())
    return dict(counts=dict(counts), items=index, queries={r: book.docs[r]["text"] for r in sheet})


if __name__ == "__main__":
    with closing(Released()) as book:
        content = inventory(book)
    save(FRAME, content)
    print(content["counts"])
    print(
        "Eligible languages",
        Counter((r["anchor"] is None, r["language"]) for r in content["items"].values()),
    )
