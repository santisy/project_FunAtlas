"""Construct a blinded document-disjoint triage test from the private bilingual index."""

from collections import Counter, defaultdict

from research.label_recovery.panel import same_or_new
from scripts.studio.field import coverage_draw as draw
from scripts.studio.field import passage_index as index
from scripts.studio.field.coverage_draw_rank import signal
from scripts.studio.field.release import SENSITIVE

from .queue import FRESH, file_hash
from .receipts import canonical, digest, private_root
from .restore import FOLDER, ROOT
from .run import read_lines, save

LOCAL = ROOT / "filter"
PUBLIC = FOLDER / "prefilter"
SEED = "FunAtlas/triage-01/"
QUOTA = dict(english=40, schinese=20)


def order(key):
    return digest((SEED + key).encode())


def outside(genre, blocked, spans):
    selected = defaultdict(list)
    meta = {}
    with index._open(draw.PRIVATE / "passages", genre) as db:
        for doc, app, lang, sha in db.execute("select rowid,app,language,sha from documents"):
            body = sha.hex()
            if body[:14] in blocked:
                continue
            meta[doc] = (app, lang, body)
            selected[lang].append((order("out/" + body), doc))
        wanted = {
            doc for lang, items in selected.items() for _, doc in sorted(items)[: 3 * QUOTA[lang]]
        }
        if not wanted:
            raise ValueError("No unseen documents")
        best = {}
        for doc, pos, text in db.execute(
            "select doc,start,text from passages where doc in ("
            + ",".join("?" for _ in wanted)
            + ") order by rowid",
            sorted(wanted),
        ):
            if SENSITIVE.search(text) or digest(text.encode())[:10] in spans:
                continue
            if doc not in best or len(text) > len(best[doc][1]):
                best[doc] = (pos, text)
    for lang, items in selected.items():
        count = 0
        for _, doc in sorted(items)[: 3 * QUOTA[lang]]:
            if doc not in best:
                continue
            app, _, sha = meta[doc]
            pos, text = best[doc]
            hit = index._hit(app, lang, text, sha, pos)
            if sha[:14] in blocked or hit.span[:10] in spans:
                continue
            capture = draw.ARCHIVE / ("steam" if genre == "deckbuilder" else "casual-steam")
            source = index.verify(hit, capture)
            yield {
                "key": hit.key,
                "genre": genre,
                "app": app,
                "source": source.model_dump(mode="json"),
                "passage": text,
                "span": {"start": pos, "end": hit.end, "sha256": hit.span},
            }
            blocked.add(sha[:14])
            spans.add(hit.span[:10])
            count += 1
            if count == QUOTA[lang]:
                break
        if count != QUOTA[lang]:
            raise ValueError("Not enough untouched sources")


def freeze():
    private_root(LOCAL)
    PUBLIC.mkdir(parents=True, exist_ok=True)
    _, hist = draw.frame(draw.PRIVATE)
    hist.block_keys()
    blocked = set(hist.bodies)
    spans = set(hist.spans)
    for row in read_lines(FRESH):
        blocked.add(row["source"]["sha256"][:14])
        spans.add(row["span"]["sha256"][:10])
    groups = defaultdict(list)
    for row in read_lines(ROOT / "private/fresh.jsonl"):
        groups[row["genre"], row["source"]["language"]].append(row)
    chosen = []
    for (_genre, lang), items in sorted(groups.items()):
        for r in sorted(items, key=lambda r: order("in/" + r["key"]))[: QUOTA[lang]]:
            chosen.append(("selected", r))
    for genre in sorted({g for g, _ in groups}):
        for r in outside(genre, blocked, spans):
            chosen.append(("outside", r))
    if (
        len(chosen) != 720
        or len({r["source"]["sha256"] for _, r in chosen}) != 720
        or len({r["span"]["sha256"] for _, r in chosen}) != 720
    ):
        raise ValueError("Incorrect study frame")
    ordered = sorted(chosen, key=lambda entry: order("sort/" + entry[1]["key"]))
    data = []
    for group, r in ordered:
        lang = r["source"]["language"]
        data.append(
            dict(
                id=order("blind/" + r["key"])[:16],
                key=r["key"],
                group=group,
                app=r["app"],
                language=lang,
                genre=r["genre"],
                source=r["source"]["sha256"],
                span=r["span"]["sha256"],
                passage=r["passage"],
                signal=signal(r["passage"], lang == "schinese") is not None,
            )
        )
    if len({r["id"] for r in data}) != 720:
        raise ValueError("Repeated opaque ID")
    save(LOCAL / "mapping.jsonl", data)
    hashes = {"mapping.jsonl": file_hash(LOCAL / "mapping.jsonl")}
    for i in range(3):
        name = f"packet-{i}.jsonl"
        save(LOCAL / name, [{"id": r["id"], "passage": r["passage"]} for r in data[i::3]])
        hashes[name] = file_hash(LOCAL / name)
    info = {
        "plan": file_hash(FOLDER / "prefilter.md"),
        "draw": file_hash(FOLDER / "filter_draw.py"),
        "seed": SEED,
        "quota": QUOTA,
        "items": len(data),
        "documents": len({r["source"] for r in data}),
        "private": hashes,
    }
    same_or_new(PUBLIC / "sample.json", canonical(info) + b"\n")
    print(hashes, Counter((r["group"], r["signal"]) for r in data))


if __name__ == "__main__":
    freeze()
