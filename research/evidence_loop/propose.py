"""Source-only extraction and independent masking. All excerpts stay outside released files."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path

from funatlas.flash import Flash
from funatlas.studio.engine import encode
from funatlas.studio.service import select_pack
from research.maker_questions.run import questions
from scripts.studio.field.account_candidate import extract
from scripts.studio.field.account_fidelity import assess
from scripts.studio.field.account_leads import materialize
from scripts.studio.field.passage_index import Hit, _reviews

from .discover import ARCHIVE, location
from .meter import StudyMeter, Tape, exclusive, read
from .terms_dev import ROOT


def file_hash(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def locate(pack, record, genre, rank):
    archive = ARCHIVE / ("steam" if genre == "deckbuilder" else "casual-steam")
    for row, _ in _reviews(archive, record["app"], []):
        if row["sha256"] == record["sha256"]:
            text = row["text"].encode()[record["start"] : record["end"]].decode()
            hit = Hit(**record, text=text)
            item = materialize(hit, pack, ARCHIVE, genre, rank)
            if location(item) != record:
                raise ValueError("Lead mismatch")
            return item
    raise ValueError("Source no longer available")


def selected(pack, folder, rows):
    selected = {}
    hashes = {s.sha256 for s in pack.sources.values()}
    spans = {n.span.sha256 for n in pack.notes.values()}
    for row in rows:
        report = read(folder / row["id"] / "leads.json")
        for i in report["keep"]:
            target = report["pool"][i]
            if target["sha256"] in hashes or target["span"] in spans:
                continue
            hashes.add(target["sha256"])
            spans.add(target["span"])
            item = locate(pack, target, row["genre"], i)
            selected[item.key] = item
    return selected


def same(path: Path, obj, live):
    if live and not path.exists():
        exclusive(path, obj)
    if read(path) != obj:
        raise ValueError(f"Changed {path.name}")


def prepare(candidates, base, scope, live):
    def process(item):
        tap = Tape(base / "extract-json" / item.key, scope, live)
        result, disposition = extract(tap, item)
        assessment = {}
        if result:
            assessment = assess(tap, item.text, result.note.statement)
        tap.complete()
        return {
            "key": item.key,
            "state": disposition,
            "row": result.model_dump(mode="json") if result else None,
            "check": tap.calls[-1]["reply"]["input_sha256"],
            **assessment,
        }

    with ThreadPoolExecutor(max_workers=3) as pool:
        records = list(pool.map(process, candidates.values()))
    same(base / "records.json", records, live)
    print(Counter(r["state"] for r in records))
    print(Counter(r["result"] for r in records if r["row"]))
    panel, mapping = [], {}
    for r in records:
        if r["row"] is None:
            continue
        note = r["row"]["note"]
        key = r["key"]
        label = sha256(f"masked-player/{scope}/{key}".encode()).hexdigest()[:16]
        mapping[label] = key
        panel.append(
            {
                "id": label,
                "passage": candidates[key].text,
                "claim": {k: note[k] for k in ("statement", "topics", "kind")},
                "features": {
                    k: v
                    for k, v in note["experience"].items()
                    if k not in ("stance", "review") and v
                },
            }
        )
    if len(panel) != len(mapping):
        raise ValueError("Ambiguous masking")
    target = base / "panel.jsonl"
    data = "".join(encode(r) + "\n" for r in sorted(panel, key=lambda r: r["id"]))
    if live and not target.exists():
        with target.open("x", encoding="utf-8") as f:
            f.write(data)
    if data.encode() != target.read_bytes():
        raise ValueError("Panel drift")
    same(base / "mapping.json", mapping, live)
    print(len(panel), file_hash(target))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    live = StudyMeter(Flash()) if args.live else None
    pack = select_pack(expanded=True)
    if pack.revision != read(Path(__file__).with_name("registration.json"))["edition"]:
        raise ValueError("Select the frozen parent")
    items = selected(pack, ROOT, questions())
    print("Unique items", len(items))
    prepare(items, ROOT, "dev", live)


if __name__ == "__main__":
    main()
