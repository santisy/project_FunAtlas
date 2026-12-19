"""Export versioned public data. Local observations, reviews and operator deltas stay outside."""

from __future__ import annotations

import argparse
import json
import os
import tempfile
from collections import Counter
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from funatlas.studio import snapshot
from funatlas.studio.genres import LABELS
from funatlas.studio.sources import Record
from scripts.studio import snapshot_tables as tables
from scripts.studio.package import manifest

from .knowledge import IndexRow, Knowledge, Link, Tradeoff, load

HERE = Path(__file__).parent
GUIDE = """# FunAtlas reference tables

Join games.jsonl to evidence.jsonl through app and the note_keys or lead_keys lists. Each evidence key is unique. Use references.jsonl for the companion's narrower set. Its key resolves to one evidence row, including the source URL, document digest, UTF-8 span, date, wording and limits. A Steam review locator can return many or no reviews. No raw player text is distributed.

A player account describes one reported experience. The experience fields are optional. An announcement describes a dated change. Only explicit context can support a stated rationale. Read the scope and limit on each annotation. A rule summary describes a procedure. Store leads aid discovery only. All personal responses are paraphrases. No field establishes prevalence, enjoyment or cause.

The tradeoffs list joins questions.jsonl on key. These editorial questions, possible benefits, risks and suggested tests are prompts for investigation. Topic membership alone does not support the conjecture. A row with an empty list is still usable as a reference. Links in links.jsonl identify a shared operation in two distinct sources from the same title. Resolve both first and second. They may concern different versions. A link adds no new observation.

Admission describes the inspection policy. Entries marked local_review were separately read for local display and remain excluded from the companion's hosted workflow. A client with its own remote model can send any record it reads to its own provider. Review the client's data policy. The table does not include private project feedback or personal playtest data.

Use version.json for counts, companion revision and topic names. Each schema describes one UTF-8 JSON line. Verify all file bytes against CHECKSUMS.sha256 from a trusted copy. See wiki-notice.md and per-row wiki credits for attributions and the applicable share-alike terms. Third-party material retains its own terms. This export does not assign a license to the project.
"""


def census(k: Knowledge) -> dict[str, Any]:
    p = k.pack
    keys = k.index.keys()
    sources = Counter(p.notes[key].digest for key in keys)
    statements = Counter(" ".join(p.notes[key].statement.casefold().split()) for key in keys)
    spans = Counter(p.notes[key].span.sha256 for key in keys)
    parts: Counter[tuple[bool, bool]] = Counter()
    for key, row in k.index.items():
        exp = p.notes[key].experience
        if row.role == "player":
            parts[(bool(exp and exp.condition), bool(exp and exp.response))] += 1
    areas = {}
    for area in k.questions:
        selected = [r for r in k.index.values() if area in r.tradeoffs]
        areas[area] = dict(
            references=len(selected),
            games=len({p.apps[r.key] for r in selected}),
            roles=dict(Counter(r.role for r in selected)),
        )
    cohorts = {}
    for group, name in LABELS.items():
        apps = {app for app in p.catalog if p.genres[app] == group}
        eligible = [v for key, v in k.index.items() if p.apps[key] in apps]
        cohorts[group] = {
            "name": name,
            "catalog": len(apps),
            "games": sum(bool(k.by_app.get(a)) for a in apps),
            "games_with_multiple_roles": sum(
                len({k.index[key].role for key in k.by_app.get(a, ())}) >= 2 for a in apps
            ),
            "games_with_links": len({p.apps[e.first] for e in k.links if p.apps[e.first] in apps}),
            "references": len(eligible),
            "roles": dict(Counter(v.role for v in eligible)),
        }
    return {
        **k.summary(),
        "cohorts": cohorts,
        "version_label_present": dict(
            Counter(r.role for k1, r in k.index.items() if p.notes[k1].version)
        ),
        "source_dates_present": dict(
            Counter(
                r.role
                for k1, r in k.index.items()
                if p.sources[p.notes[k1].source].created is not None
            )
        ),
        "channels": dict(Counter(p.sources[p.notes[key].source].channel for key in keys)),
        "unique_documents": len(sources),
        "repeated_document_rows": sum(n - 1 for n in sources.values()),
        "repeated_statement_rows": sum(n - 1 for n in statements.values()),
        "repeated_span_rows": sum(n - 1 for n in spans.values()),
        "unassigned_topics": sum(not r.tradeoffs for r in k.index.values()),
        "experience_fields": dict(
            both=parts[True, True],
            condition_only=parts[True, False],
            response_only=parts[False, True],
            neither=parts[False, False],
        ),
        "by_question": areas,
    }


def files(knowledge: Knowledge) -> dict[str, bytes]:
    """Use identical public rows for the dataset and for direct citation resolution."""
    if knowledge.pack is not knowledge.base.pack:
        raise ValueError(
            "Publish the checked base only. Operator updates require their own release."
        )
    blobs = tables.project(knowledge.base)
    blobs.pop("CHECKSUMS.sha256")
    tables_to_write: list[tuple[str, type[Record], Iterable[Record]]] = [
        ("references", IndexRow, knowledge.index.values()),
        ("questions", Tradeoff, knowledge.questions.values()),
        ("links", Link, knowledge.links),
    ]
    for name, schema, rows in tables_to_write:
        blobs[name + ".jsonl"] = b"".join(snapshot.encode(r) for r in rows)
        blobs[name + ".schema.json"] = tables.pretty(schema.model_json_schema())
    version = json.loads(blobs["version.json"])
    version.update(format="funatlas-reference-tables-1", companion=census(knowledge))
    blobs["version.json"] = tables.pretty(version)
    blobs["README.md"] = GUIDE.encode()
    blobs["CHECKSUMS.sha256"] = manifest(blobs)
    return blobs


def publish(path: Path, blobs: dict[str, bytes], *, check: bool = False) -> None:
    if path.is_symlink() or path.absolute() != path.resolve():
        raise ValueError("Choose a directory without symlinks or relative traversal.")
    if not path.exists() and not check:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
            stage = Path(tmp) / "export"
            stage.mkdir()
            for name, raw in blobs.items():
                if not name or Path(name).name != name:
                    raise ValueError("Invalid export name")
                (stage / name).write_bytes(raw)
            with tables.directory(stage) as fd:
                tables.verify(fd, blobs)
            if path.exists() or path.is_symlink():
                raise FileExistsError(path)
            os.rename(stage, path)
    with tables.directory(path) as fd:
        tables.verify(fd, blobs)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=Path("dist/FunAtlas-data"))
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    k = load()
    blobs = files(k)
    publish(args.out, blobs, check=args.check)
    print("Verified", len(blobs), "files in", args.out)
    print(json.dumps(census(k), indent=2))


if __name__ == "__main__":
    main()
