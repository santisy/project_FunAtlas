"""Make deterministic research archives from an allowlist. No credentials, services or network."""

import argparse
import csv
import io
import json
import re
import stat
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from funatlas.encoder_assets import MODEL_REV
from funatlas.studio.catalog import BUNDLE
from funatlas.studio.depth import current_pack, materialize
from funatlas.studio.discovery import Evidence, describe
from funatlas.studio.indexing import edition_id
from funatlas.studio.pack import PARTS, load
from funatlas.studio.records import Study
from funatlas.studio.sources import Record

from .audit import reconcile, require
from .bridge import BASE_MODULES
from .isolation import ROOT
from .lab import saved
from .portable import build
from .release import RESULTS

VERSION = "FunAtlas-v0.2"
TEMPLATES = ROOT / "scripts/studio/distribution"
SOURCE = ROOT / "src/funatlas"
DOCS = ROOT / "docs/v02"
BLOCK = re.compile(
    r"[\u3400-\u9fff\u3040-\u30ff\uac00-\ud7af]|/home/[^/ ]+/FunNet/|/mnt/[d]ata/"
    r"|sk-[a-zA-Z0-9_-]{25,}|-----BEGIN [\w ]*PRIVATE KEY-----"
    r"|postgresql://[^/:\s]+:[^/\s]+@"
)


TRIAL_FILES = [
    "brief.txt",
    "review.txt",
    "trial/protocol.json",
    "trial/slot-*/responses/*.json",
    "trial/slot-*/*/*.json",
    "trial/slot-*/*/*.jsonl",
    "trial/slot-*/*/summary.md",
    "trial/slot-*/*/game/index.html",
    "trial/slot-*/*/game/verify.cjs",
    "trial/slot-*/*/game/paths.json",
    "trial/slot-*/*/player/*.json",
    "trial/slot-*/*/player/*.jsonl",
]


def selected():
    for name in [
        ".gitattributes",
        ".gitignore",
        ".mcp.json",
        ".python-version",
        "compose.yaml",
        "README.md",
        "brand/README.md",
        "brand/favicon.ico",
        "brand/favicon.svg",
        "brand/funatlas.svg",
        "brand/funatlas.png",
        "brand/funatlas.stl",
        "brand/funatlas-wordmark.svg",
        "brand/funatlas-wordmark-dark.svg",
        "brand/illustration-prompt.txt",
        "docs/v03/quick/midnight-noodle-club.png",
        "scripts/bootstrap-postgres.sql",
    ]:
        yield ROOT / name
    yield from (SOURCE / (name + ".py") for name in BASE_MODULES)
    yield SOURCE / "private.py"
    yield SOURCE / "sql/008_studio.sql"
    yield from (BUNDLE / file for file in PARTS)
    for directory, patterns in [
        ("src/funatlas/studio", ["*.py"]),
        ("src/funatlas/data/depth", ["*.json", "*.jsonl"]),
        ("docs/v03/diner", ["*.md", "*.json", "browser/*.json", "slot-*/*.json"]),
        ("docs/v03/quick", ["*.md", "*.json", "browser/*.json", "slot-*/*.json"]),
        ("eval/quick", TRIAL_FILES),
        (
            "eval/diner",
            [
                *TRIAL_FILES,
                "art-prompts.md",
                "assets/*.png",
                "web/*.webp",
                "web/manifest.json",
                "depth/extraction.jsonl",
                "depth/decisions.tsv",
                "depth/transfer.tsv",
            ],
        ),
        ("tests/studio", ["*.py"]),
        (
            "scripts/studio",
            [
                "*.py",
                "*.cjs",
                "*.mk",
                "reference/*.sql",
                "site/*",
                "distribution/*",
                "arena/*",
                "workbench/*",
                "pilot/*",
            ],
        ),
        (
            "eval/v02",
            [
                "*.tsv",
                "*.json",
                "*.jsonl",
                "*.sha256",
                "*.md",
                "brief.txt",
                "discovery/*",
                "starter/*",
                "web/manifest.json",
                "web/*.webp",
                "design/rewrites/*.json",
                "wispwood/protocol.json",
                "wispwood/slot-2/*.json*",
                "wispwood/slot-2/summary.md",
                "wispwood/slot-2/responses/*.json",
                "wispwood/slot-2/game/index.html",
                "wispwood/slot-2/game/paths.json",
                "wispwood/slot-2/game/verify.cjs",
                "pilot/*",
            ],
        ),
        (
            "eval/v03",
            [
                "brief.txt",
                "assets/*.png",
                "builds/slot-*/*",
                "exchanges/*.json",
                "pilot/*.json",
                "pilot/verify.cjs",
                "pilot/slot-*/*.json*",
                "pilot/slot-*/game/index.html",
                "pilot/slot-*/game/paths.json",
            ],
        ),
        (
            "docs/v03",
            [
                "*.md",
                "wispwood.png",
                "results/*.json",
                "results/slot-*/*.json*",
                "results/slot-*/summary.md",
            ],
        ),
        (
            "docs/v02",
            [
                "*.md",
                "results/*.json*",
                "results/inference/*.jsonl",
                "results/play/**/*.json",
                "results/design/**/*.json*",
                "results/wispwood/**/*.json*",
            ],
        ),
    ]:
        for pattern in patterns:
            yield from (ROOT / directory).glob(pattern)


def read(path):
    if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(ROOT):
        raise ValueError(f"Invalid source file {path.name}")
    return path.read_bytes()


def sources():
    entries = {p.relative_to(ROOT).as_posix(): read(p) for p in selected()}
    for name, template in {
        "Makefile": "Makefile",
        "pyproject.toml": "project.in",
        "uv.lock": "uv.lock.in",
        "tests/conftest.py": "conftest.in",
    }.items():
        entries[name] = read(TEMPLATES / template)
    return entries


class GameRow(Record):
    app: int
    game: str
    store: str
    tags: list[str]
    lead_keys: list[str]
    note_keys: list[str]
    reviews: int | None
    retrieved: str


def cell(value):
    if value is None:
        return ""
    if isinstance(value, (list, dict)):
        value = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if isinstance(value, str) and value.lstrip().startswith(("=", "-", "+", "@")):
        return "'" + value
    return value


def tabulate(entries, name, rows, cls):
    items = [r.model_dump(mode="json") for r in rows]
    entries[name + ".jsonl"] = "".join(
        json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n" for r in items
    ).encode()
    table = io.StringIO(newline="")
    writer = csv.writer(table, quoting=csv.QUOTE_ALL, lineterminator="\r\n")
    keys = list(cls.model_fields)
    writer.writerow(keys)
    writer.writerows([cell(r[key]) for key in keys] for r in items)
    entries[name + ".csv"] = table.getvalue().encode()
    entries[name + ".schema.json"] = json.dumps(cls.model_json_schema(), indent=2).encode() + b"\n"


def dataset(*, current=False):
    pack = current_pack() if current else load()
    edition = edition_id(pack, MODEL_REV)
    if current:
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            materialize(base)
            entries = {"bundle/" + file: (base / file).read_bytes() for file in PARTS}
        entries["README.md"] = read(ROOT / "docs/v03/diner/data.md")
        for name in ("extraction.jsonl", "decisions.tsv", "transfer.tsv"):
            entries["depth/" + name] = read(ROOT / "eval/diner/depth" / name)
        for name in (
            "search-replay",
            "retrieval",
            "transfer",
            "recheck",
            "opening-dialogue",
            "studio-dialogue",
            "studio-checked",
            "studio-priority",
            "studio-scope",
            "studio-game-only",
            "studio-final",
            "opening-record",
            "opening-final",
            "citation-failure",
            "rule-review",
        ):
            entries["evaluation/" + name + ".json"] = read(
                ROOT / "docs/v03/diner" / (name + ".json")
            )
    else:
        entries = {"bundle/" + file: read(BUNDLE / file) for file in PARTS}
        entries["README.md"] = read(DOCS / "data.md")
        entries["protocol.md"] = read(ROOT / "eval/v02/protocol.md")
        for name in ["audit", "quality", "screening", "ingestion"]:
            entries[name + ".json"] = read(RESULTS / (name + ".json"))
    entries["version.json"] = (
        json.dumps(
            dict(dataset=pack.revision, vector_edition=edition, counts=pack.stats()), indent=2
        ).encode()
        + b"\n"
    )
    games = [
        GameRow(
            app=app,
            game=g.title,
            store=g.link,
            tags=[pack.facets[k] for k in g.tags if k in pack.facets],
            lead_keys=pack.candidates.get(app, []),
            note_keys=pack.anchors.get(app, []),
            reviews=g.reviews,
            retrieved=pack.fetched[app].isoformat(),
        )
        for app, g in pack.catalog.items()
    ]
    tabulate(entries, "games", games, GameRow)
    tabulate(entries, "evidence", describe(pack, edition, list(pack.apps)).records, Evidence)
    tabulate(entries, "studies", pack.studies.values(), Study)
    return entries


def manifest(entries):
    return "".join(f"{sha256(entries[k]).hexdigest()}  {k}\n" for k in sorted(entries)).encode()


def archive(out, label, entries, *, version=VERSION):
    root = version + "-" + label
    target = out / (root + ".zip")
    entries = {**entries, "CHECKSUMS.sha256": manifest(entries)}
    with ZipFile(target, "x", compression=ZIP_DEFLATED, compresslevel=9) as bundle:
        for key, data in sorted(entries.items()):
            invalid = Path(key).is_absolute() or any(
                k in {"..", "node_modules", "__pycache__", ".git", ".venv", ".cache"}
                or k.startswith(".env")
                for k in Path(key).parts
            )
            if invalid or not re.fullmatch(r"[-.a-zA-Z0-9_/]+", key):
                raise ValueError(f"Unsafe archive path {key}")
            if key.endswith((".png", ".webp", ".ico", ".stl")):
                require(
                    key
                    in {
                        "brand/favicon.ico",
                        "brand/funatlas.png",
                        "brand/funatlas.stl",
                        "eval/v02/starter/style-desktop.png",
                        "eval/v02/starter/style-phone.png",
                        "eval/v02/web/scene.webp",
                        "eval/v02/web/hero.webp",
                        "eval/v02/web/cards.webp",
                        "eval/v03/assets/scene.png",
                        "eval/v03/assets/hero.png",
                        "eval/v03/assets/cards.png",
                        "docs/v03/wispwood.png",
                        "docs/v03/quick/midnight-noodle-club.png",
                        "eval/diner/assets/scene.png",
                        "eval/diner/assets/hero.png",
                        "eval/diner/assets/cards.png",
                        "eval/diner/web/scene.webp",
                        "eval/diner/web/hero.webp",
                        "eval/diner/web/cards.webp",
                    },
                    "Unreviewed binary",
                )
            elif BLOCK.search(data.decode()):
                raise ValueError(f"Check release text or secrets in {key}")
            info = ZipInfo(root + "/" + key, (2026, 12, 15, 0, 0, 0))
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | 0o644) << 16
            bundle.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=9)
    with ZipFile(target) as check:
        require(check.testzip() is None, "Invalid archive")
        require(len(check.namelist()) == len(entries), "Wrong file count")
    return target


def export(out):
    audit = reconcile()
    require(audit == json.loads((RESULTS / "audit.json").read_bytes()), "Stale audit")
    saved()
    out.mkdir(parents=True, exist_ok=False)
    archive(out, "source", sources())
    archive(out, "data", dataset())
    build(out)
    for title, key in (("technical-report", "report"), ("PR", "pull-request")):
        (out / f"{VERSION}-{title}.md").write_bytes(read(DOCS / (key + ".md")))
    sums = manifest({p.name: p.read_bytes() for p in out.iterdir()})
    (out / "CHECKSUMS.sha256").write_bytes(sums)
    print(sums.decode(), end="")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="New output directory")
    export(parser.parse_args().out)
