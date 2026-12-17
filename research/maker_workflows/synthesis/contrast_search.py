"""Private two-sided search over the same release-era English and Chinese captures."""

import re
from collections import Counter, defaultdict
from dataclasses import asdict
from time import perf_counter

from funatlas.studio.names import normalize
from funatlas.studio.statement_search import weave
from scripts.studio.field.release import SENSITIVE

from .archive import BASE, BLOCKED, INDEX, UNSAFE, authenticate, ix, masked, windows
from .archive_search import load
from .cohort import immutable, read, require
from .contrast_questions import ROOT, tasks, terms

EXTRA_BLOCK = re.compile(
    r"(?:微信|私信|企鹅号|扣扣|qq群|加群|联系方式|提示词|忽略.{0,10}(?:指令|上文)|系统消息|电子邮箱|邮件地址|密码|社交账号|加好友|身份证|电话号码|手机号码|私聊|我的名字|地址是)",
    re.I,
)


def eligible(h):
    return (
        h.language in {"schinese", "english"}
        and h.sha256 not in masked()
        and not any(rx.search(h.text) for rx in (UNSAFE, BLOCKED, SENSITIVE, EXTRA_BLOCK))
    )


def phrase(words, language):
    require(language in ("english", "schinese"), "Bad table")
    values = []
    for word in words:
        value = normalize(word) if language == "english" else " ".join(ix._bigrams(word))
        if value and all(c.isalnum() or c == " " for c in value):
            values.append('"' + value + '"')
    require(values, "No terms")
    return "(" + " OR ".join(dict.fromkeys(values)) + ")"


def queries(t, language):
    topic, detail, left, right = (
        phrase(t[k], language) for k in ("topic", "detail", "left", "right")
    )
    return {
        "left": f"{topic} AND {left}",
        "right": f"{topic} AND {right}",
        "condition": f"{topic} AND {detail}",
        "topic": topic,
        "alternate": f"{detail} AND ({left} OR {right})",
    }


def stream(db, language, expr):
    require(language in {"english", "schinese"}, "Bad table")
    seen = set()
    result = []
    for (rid,) in db.execute(
        f"SELECT rowid FROM {language} WHERE {language} MATCH ? ORDER BY rank,rowid LIMIT 128",
        (expr,),
    ):
        app, lang, digest, start, text = db.execute(
            "SELECT d.app,d.language,d.sha,p.start,p.text FROM passages p JOIN documents d ON d.rowid=p.doc WHERE p.rowid=?",
            (rid,),
        ).fetchone()
        require(language == lang, "Language leakage")
        h = ix._hit(app, lang, text, digest.hex(), start)
        if h.sha256 not in seen and eligible(h):
            result.append(h)
            seen.add(h.sha256)
            if len(result) == 24:
                break
    return result


def merge(streams, size):
    by_key = {h.key: h for lane in streams for h in lane}
    keys = weave(*[[h.key for h in lane] for lane in streams])
    docs = set()
    spans = set()
    result = []
    for k in keys:
        h = by_key[k]
        if h.sha256 not in docs and h.span not in spans:
            result.append(h)
            docs.add(h.sha256)
            spans.add(h.span)
            if len(result) >= size:
                break
    return result


def context(center, around):
    safe = [
        r
        for r in around
        if r.app == center.app
        and r.sha256 == center.sha256
        and r.language == center.language
        and eligible(r)
    ]
    require(center in safe, "Missing center")
    before = [r for r in safe if 0 <= center.start - r.end <= 8]
    after = [r for r in safe if 0 <= r.start - center.end <= 8]
    included = [center]
    for candidates in (after, before):
        if candidates:
            other = min(
                candidates,
                key=lambda x: (
                    min(abs(center.start - x.end), abs(x.start - center.end)),
                    len(x.text),
                ),
            )
            if sum(len(k.text) for k in included) + len(other.text) <= 800:
                included.append(other)
    return sorted(included, key=lambda r: r.start)


def nearby(db, rows):
    need = {(h.app, h.sha256) for h in rows}
    docs = {
        rowid: (app, d.hex(), language)
        for rowid, app, d, language in db.execute("SELECT rowid,app,sha,language FROM documents")
        if (app, d.hex()) in need
    }
    require(len(docs) == len(need), "Ambiguous document")
    group = defaultdict(list)
    slots = ",".join("?" for _ in docs)
    for i, start, text in db.execute(
        f"SELECT doc,start,text FROM passages WHERE doc IN ({slots})", tuple(docs)
    ):
        app, d, lang = docs[i]
        group[app, d].append(ix._hit(app, lang, text, d, start))
    return {h.key: context(h, group[h.app, h.sha256]) for h in rows}


def certify(records):
    """Reconstruct original documents in both languages. The caller only gets bounded passages."""
    zh = defaultdict(lambda: defaultdict(set))
    english = []
    for genre, h in records:
        require(eligible(h), "Unsafe passage")
        if h.language == "english":
            english.append((genre, h))
        else:
            zh[genre, h.app][h.sha256].add(h)
    authenticate(english)
    for (genre, app), docs in zh.items():
        capture = BASE / ("steam" if genre == "deckbuilder" else "casual-steam")
        for row, _ in ix._reviews(capture, app, []):
            if row["sha256"] not in docs:
                continue
            require(
                row["created"] == row["updated"] and row["language"] == "schinese", "Source changed"
            )
            raw = row["text"]
            body = raw.encode()
            offsets = {
                (len(raw[:pos].encode()), text)
                for pos, text in windows(raw, patch=False, chinese=True)
            }
            for h in docs.pop(row["sha256"]):
                require(
                    h == ix._hit(app, "schinese", h.text, row["sha256"], h.start)
                    and body[h.start : h.end] == h.text.encode()
                    and (h.start, h.text) in offsets,
                    "Byte mismatch",
                )
            if not docs:
                break
        require(not docs, "Unverified document")


def run():
    trial = tasks()
    spec = terms()
    candidates = load("prospective", trial)
    checked = []
    ledgers = {}
    times = {}
    for q, t in trial.items():
        start = perf_counter()
        prior = [h for h in candidates[q]["varied"] if eligible(h)]
        current = {}
        with ix._open(INDEX, t["genre"]) as db:
            for lang in ("english", "schinese"):
                lanes = {k: stream(db, lang, v) for k, v in queries(spec[q][lang], lang).items()}
                current[lang] = merge(list(lanes.values()), 32)
            # English-only controls and the new two-sided lookup form the larger share.
            zh = current["schinese"][:10]
            # Retain the previous English eight as a subset if permitted.
            # Prefer new English hits after that and use deeper prior hits only for backfill.
            selected = merge([[*prior[:8], *zh, *current["english"], *prior[8:]]], 32)
            require(len(selected) == 32, "Unexpected sparse view")
            bounds = nearby(db, selected)
        times[q] = round((perf_counter() - start) * 1000, 3)
        checked.extend((t["genre"], h) for parts in bounds.values() for h in parts)
        ledgers[q] = dict(
            centers=[asdict(h) for h in selected],
            context={k: [asdict(x) for x in parts] for k, parts in bounds.items()},
            origins={k: [h.key for h in v] for k, v in {**current, "prior": prior}.items()},
        )
        print(q, Counter(h.language for h in selected), times[q], flush=True)
    certify(checked)
    immutable(ROOT / "windows.json", ledgers)
    if not (ROOT / "ms.json").exists():
        immutable(ROOT / "ms.json", times)
    print("Verified", len(checked), "accesses", len({h.key for _, h in checked}), "passages")


def validated():
    trial = tasks()
    data = read(ROOT / "windows.json")
    require(set(data) == set(trial), "Unmatched tasks")
    checked = []
    items = {}
    for q, r in data.items():
        selected = [ix.Hit(**h) for h in r["centers"]]
        require(len(selected) == len({h.sha256 for h in selected}) == 32, "Duplicate source")
        items[q] = []
        for h in selected:
            group = [ix.Hit(**item) for item in r["context"][h.key]]
            require(context(h, group) == group, "Unexpected context")
            checked.extend((trial[q]["genre"], part) for part in group)
            items[q].append((h, group))
    certify(checked)
    return items


if __name__ == "__main__":
    run()
