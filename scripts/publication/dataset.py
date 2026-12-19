"""Select only citable rows from a known release. No database or network access."""

from __future__ import annotations

import json
from collections import Counter
from hashlib import sha256
from pathlib import Path
from typing import Any

SOURCE = Path("dist/FunAtlas-data")
MANIFEST = "d5e08d37638343fe967bb83490951919ec19aa90e9d9489bf46ded6d71fe95da"
TABLES = ("references", "games", "questions", "links")
type Row = dict[str, Any]


def pinned(folder: Path, manifest_sha256: str) -> dict[str, bytes]:
    """Require the full, unchanged base export and ignore all local runtime state."""
    if folder.absolute() != folder.resolve() or not folder.is_dir():
        raise ValueError("Expected a real export directory.")
    checks = folder / "CHECKSUMS.sha256"
    if checks.is_symlink() or not checks.is_file():
        raise ValueError("Missing release manifest")
    raw = checks.read_bytes()
    if sha256(raw).hexdigest() != manifest_sha256:
        raise ValueError("Unexpected release manifest.")
    entries: dict[str, bytes] = {}
    for line in raw.decode().splitlines():
        expected, name = line.split("  ", 1)
        path = folder / name
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Missing regular file {name}")
        data = path.read_bytes()
        if sha256(data).hexdigest() != expected:
            raise ValueError(f"Changed release file {name}")
        entries[name] = data
    if {p.name for p in folder.iterdir()} != set(entries) | {checks.name}:
        raise ValueError("Extra files in the base export.")
    entries[checks.name] = raw
    return entries


def read_export(folder: Path) -> dict[str, bytes]:
    return pinned(folder, MANIFEST)


def reference(source: Row, index: Row) -> Row:
    """Keep the observation, interpretation limits and local receipt together."""
    if index["key"] != source["key"] or source["source"] == "store":
        raise ValueError("Missing release evidence")
    experience = source.get("experience") or {}
    wiki = source.get("wiki") or {}
    if source["source"] == "wiki" and not all(
        wiki.get(k) for k in ("credit", "url", "history", "license_url", "changes")
    ):
        raise ValueError("Incomplete article attribution")
    return {
        "key": index["key"],
        "game": source["game"],
        "statement": source["statement"],
        "limit": source["limit"],
        "role": index["role"],
        "source": source["source"],
        "app": source["app"],
        "genre": source["genre"],
        "topics": source["topics"],
        "question_keys": index["tradeoffs"],
        "recorded": source["recorded"],
        "version": source["version"],
        "language": source["language"],
        "mechanic": experience.get("mechanic"),
        "condition": experience.get("condition"),
        "response": experience.get("response"),
        "stance": experience.get("stance"),
        "experience_review": experience.get("review"),
        "change": source["relation"],
        "change_context": index["annotation"],
        "discussion": source.get("discussion"),
        "wiki": source.get("wiki"),
        "recommended": source.get("recommended"),
        "early_access": source.get("early_access"),
        "source_url": source["url"],
        "document_sha256": source["digest"],
        "normalization": source["normalization"],
        "span": source["span"],
        "edited": source["edited"],
        "retrieved": source["retrieved"],
        "admission": index["admission"],
        "receipt": index["receipt"],
    }


def unique(rows: list[Row], column: str) -> dict[Any, Row]:
    keyed = {r[column]: r for r in rows}
    if len(rows) != len(keyed):
        raise ValueError(f"Duplicate {column}")
    return keyed


def project(files: dict[str, bytes]) -> dict[str, list[Row]]:
    def read(name: str) -> list[Row]:
        return [json.loads(s) for s in files[name + ".jsonl"].splitlines()]

    evidence = unique(read("evidence"), "key")
    index = unique(read("references"), "key")
    refs = {key: reference(evidence[key], item) for key, item in index.items()}
    games = unique(read("games"), "app")
    questions = unique(read("questions"), "key")
    links = read("links")
    counts: Counter[int] = Counter()
    for item in refs.values():
        game = games[item["app"]]
        if any(item[k] != game[k] for k in ("genre", "game")):
            raise ValueError(f"Incorrect game for {item['key']}")
        if set(item["question_keys"]) - questions.keys():
            raise ValueError("Unknown design question")
        counts[item["app"]] += 1
    for link in links:
        first, second = (refs[k] for k in (link["first"], link["second"]))
        if first["app"] != second["app"] or first["document_sha256"] == second["document_sha256"]:
            raise ValueError("Broken document link")
        link.update(app=first["app"], game=first["game"])

    census = json.loads(files["version.json"])["companion"]
    if (len(refs), len(games), len(counts), len(links), len(questions)) != (
        census["references"],
        census["catalog"],
        census["titles"],
        sum(census["links"].values()),
        census["tradeoffs"],
    ):
        raise ValueError("Released counts disagree")
    if Counter(r["source"] for r in refs.values()) != census["channels"]:
        raise ValueError("Unexpected source counts")
    catalog = [
        {
            "app": app,
            "game": g["game"],
            "genre": g["genre"],
            "reference_count": counts[app],
            "store": g["store"],
            "tags": g["tags"],
        }
        for app, g in games.items()
    ]
    return {
        "references": list(refs.values()),
        "games": catalog,
        "questions": list(questions.values()),
        "links": links,
    }


def wiki_notice(files: dict[str, bytes]) -> bytes:
    """Use the credit for this distribution, which has no separate wiki folder."""
    paragraphs = files["wiki-notice.md"].decode().split("\n\n")
    prior = next(i for i, p in enumerate(paragraphs) if p.startswith("In the data archive,"))
    paragraphs[prior] = (
        "For rows in the references table with source `wiki`, the `wiki` field contains "
        "the article title, revision URL, contributors’ history, license, credit and changes. "
        "Keep this attribution with each rule when exporting a subset."
    )
    return "\n\n".join(paragraphs).encode()
