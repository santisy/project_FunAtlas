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
SOURCE = ROOT / "src/funatlas"
DOCS = ROOT / "docs/v02"
BLOCK = re.compile(
    r"[\u3400-\u9fff\u3040-\u30ff\uac00-\ud7af]|/home/[^/ ]+/FunNet/|/mnt/[d]ata/"
    r"|(?<![a-zA-Z0-9])sk-[a-zA-Z0-9_-]{25,}|-----BEGIN [\w ]*PRIVATE KEY-----"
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


# These folders can sit beside ballot downloads and unfinished study captures.
# A filename extension alone never grants permission to publish a v0.4 record.
V04_DOCS = (
    "admission.md",
    "agent-queries.json",
    "agent.md",
    "backfill-plan.md",
    "casual-discovery.md",
    "casual-forum.md",
    "catalog-plan.md",
    "catalog.md",
    "chronology.md",
    "collection.md",
    "community.md",
    "constraints.md",
    "contrast-plan.md",
    "contrasts.md",
    "costs.md",
    "data.md",
    "deliberate-plan.md",
    "depth-round-plan.md",
    "detail-plan.md",
    "discussion-plan.md",
    "discussion-review.md",
    "draft-choice.md",
    "engine.md",
    "expansion-plan.md",
    "feedback.md",
    "first-turn-plan.md",
    "index-pilot.json",
    "index.json",
    "latency-initial.json",
    "performance.md",
    "plans.json",
    "playtest-quick.json",
    "playtest.md",
    "precision-audits.md",
    "precision-plan.md",
    "quality.md",
    "reference-plan.md",
    "related.md",
    "repeatability-plan.md",
    "replay-bench.json",
    "report.md",
    "review-flow.svg",
    "reviews.csv",
    "shortening-plan.md",
    "source-check-plan.md",
    "startup.md",
    "statistics-pilot.json",
    "statistics.json",
    "timing-plan.md",
    "trials.md",
    "trials/chromium.json",
    "trials/delivery.json",
    "trials/preflight.json",
    "trials/results.md",
    "trials/sky-post.png",
    "trials/summary.json",
    "trials/webkit.json",
    "updates.md",
    "usefulness-plan.md",
    "usefulness.md",
    "validation-writer-plan.md",
    "wiki-notice.md",
    "wiki.md",
)
V04_OPTIONAL_DOCS = (
    "backfill.md",
    "depth-answers-plan.md",
    "depth-answers.md",
    "depth-round.md",
    "depth-search-plan.md",
    "depth-search.md",
    "followups-plan.md",
    "followups.md",
    "latency.json",
    "limits-plan.md",
    "limits.md",
    "reference.md",
    "release.md",
    "serving.md",
    "source-check.md",
    "timing.md",
    *(
        f"studio/{browser}-{page}.json"
        for browser in ("chromium", "webkit")
        for page in ("report", "explorer", "studio")
    ),
)
WRITER_RECORDS = (
    "assignment.json",
    "calls.json",
    "panels.json",
    "registration.json",
    "report.json",
    "results.md",
    "review-a.json",
    "review-b.json",
    "sealed.json",
)


def sky_post_sources():
    """Use the two public arms and only responses in their cumulative event logs."""
    from .arena_site import SLOTS
    from .host import digest
    from .trial4.domain import ART, PAIRS
    from .trial4.study import FILES, REVIEW

    root = ROOT / "eval/v04/trials"
    for name in (
        "annotations.json",
        "art-prompts.md",
        "web/manifest.json",
        "contract.txt",
        "review.txt",
        "starter.js",
    ):
        yield root / name
    for name in ART:
        yield root / f"assets/{name}.png"
        yield root / f"web/{name}.webp"
    for variant in PAIRS:
        yield root / f"{variant}.txt"
        protocol = root / variant / "protocol.json"
        arms = json.loads(read(protocol))["arms"]
        yield protocol
        for slot, arm in zip(SLOTS, arms, strict=True):
            folder = root / variant / slot
            for phase in ("draft", "final"):
                yield from (folder / phase / name for name in FILES)
                if phase == "final" or arm["tools"]:
                    yield from (folder / phase / "player" / name for name in REVIEW)
            events = map(json.loads, read(folder / "final/events.jsonl").splitlines())
            calls = [e for e in events if e["kind"] == "mcpToolCall" and e["server"] == "funatlas"]
            require(bool(calls) == bool(arm["tools"]), "Unexpected Sky Post tool assignment")
            for number, call in enumerate(calls, 1):
                reply = folder / f"responses/{number:03d}.json"
                require(
                    digest(json.loads(read(reply))) == call["reply_sha256"],
                    "Sky Post response differs from the event log",
                )
                yield reply


MAKER_STUDY = (
    "README.md",
    "protocol.md",
    "briefs.tsv",
    "run.py",
    "score.py",
    "seal.json",
    "turns.jsonl",
    "answers.tsv",
    "sources.tsv",
    "summary.json",
    "coverage.py",
    "reader.py",
    "reader.css",
    "trace.py",
    "recover.py",
    "probe.py",
    "rewrite.py",
    "test_study.py",
    "test_followup.py",
    "followup/ledger.jsonl",
    "followup/readings.tsv",
    "followup/retrieval.json",
    "followup/review.tsv",
    "followup/seal.json",
    "followup/selection.json",
    "followup/summary.json",
    "followup/topics.json",
    "followup/trace.json",
    "followup/update.json",
    "followup/writer.jsonl",
    "prospect.md",
    "prospect.py",
    "prospect.json",
    "test_prospect.py",
    "prospect_score.py",
    "prospect.tsv",
    "prospect-score.json",
    "prospect-offsets.json",
)


def selected():
    for name in [
        "Makefile",
        "pyproject.toml",
        "uv.lock",
        "tests/conftest.py",
        ".gitattributes",
        ".gitignore",
        ".mcp.studio.json",
        ".python-version",
        "compose.yaml",
        "STUDIO.md",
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
    yield SOURCE / "sql/009_discussion.sql"
    yield SOURCE / "sql/010_wikipedia.sql"
    yield from (BUNDLE / file for file in PARTS)
    yield from (ROOT / "docs/v04" / name for name in V04_DOCS)
    yield from (ROOT / "research/maker_questions" / name for name in MAKER_STUDY)
    yield from sky_post_sources()
    for directory, patterns in [
        ("src/funatlas/studio", ["*.py"]),
        ("src/funatlas/data/v05", ["manifest.json", "observations.jsonl.gz"]),
        ("src/funatlas/data/depth", ["*.json", "*.jsonl"]),
        (
            "src/funatlas/data/field",
            [
                "manifest.json",
                "observations.jsonl",
                "screening.json",
                "rules.jsonl",
                "views.jsonl",
                "view-assessments.json",
                "timeline.jsonl",
                "taxonomy.json",
                "catalog.jsonl",
            ],
        ),
        ("docs/v04", V04_OPTIONAL_DOCS),
        (
            "eval/v04/casual",
            [
                "candidates.jsonl",
                "catalog.jsonl",
                "facets.json",
                "screened.tsv",
                "forum-summary.json",
                "loops.jsonl",
                "loop-receipts.jsonl",
                "loop-validation.tsv",
                "loop-audit.json",
            ],
        ),
        (
            "eval/v04/wiki",
            [
                "references.jsonl",
                "context.jsonl",
                "coverage.json",
                "verification.jsonl",
                "audit.json",
                "source-cards.jsonl",
                "source-seal.json",
                "validation.json",
                "validation.tsv",
                "audit-plan.json",
            ],
        ),
        (
            "eval/v04/dialogue",
            [
                "audit.json",
                "collection-lock.json",
                "collection.tsv",
                "dev-v03.json",
                "dev-v04.json",
                "holdout-lock.json",
                "holdout-selection.md",
                "holdout.tsv",
                "names.json",
                "offline-amendment.json",
                "offline.json",
                "planner-amendment.json",
                "plans.json",
                "protocol.md",
                "recovery.md",
                "retrieval-lock-1.json",
                "retrieval-lock-2.json",
                "retrieval-lock.json",
                "retrieval.json",
                "consult/assignment.json",
                "consult/panels.json",
                "consult/ratings.json",
                "consult/review-2.json",
                "consult/review.json",
                "consult/summary.json",
                "consult/transport.json",
                "consult/turns.json",
            ],
        ),
        ("eval/v04/first-turn", [*WRITER_RECORDS, "cases.json", "contexts.json"]),
        ("eval/v04/deliberate", WRITER_RECORDS),
        ("eval/v04/validation-writer", [*WRITER_RECORDS, "cases.json", "contexts.json"]),
        (
            "eval/v04/reference",
            [
                "questions.tsv",
                "negative.tsv",
                "initial.jsonl",
                "factual.jsonl",
                "followup.jsonl",
                "judgments.tsv",
                "release.jsonl",
                "seal.json",
                "runs.jsonl",
                "summary.json",
                "quality.json",
                "diagnostic.jsonl",
                "roles.jsonl",
                "role-judgments.tsv",
                "rolecheck.jsonl",
                "serving.jsonl",
                "limits.jsonl",
                "limit-judgments.tsv",
                "limits.json",
                "editable.json",
                "decisions.jsonl",
                "decisions.tsv",
                "decisions.json",
            ],
        ),
        (
            "eval/v04/dialogue/constraints",
            [
                "cases.json",
                "cases-checked.json",
                "failure.json",
                "discarded.json",
                "development.json",
                "example.json",
                "first/writer.txt",
                "first/example.json",
                "first/study.json",
                "first/review.json",
                "first/summary.json",
                "checked/study.json",
                "checked/example.json",
                "checked/review.json",
                "checked/summary.json",
            ],
        ),
        ("eval/v04/refresh", ["study.json", "update.json"]),
        (
            "eval/v04/contrast",
            [
                "seal.json",
                "cosines.json",
                "judgments.tsv",
                "summary.json",
                "followup.tsv",
                "review.json",
            ],
        ),
        *[
            (
                "eval/v04/" + folder,
                [
                    "selection.json",
                    "selection.sha256",
                    "ledger.jsonl",
                    "seal.json",
                    "review.tsv",
                    "update.json",
                    "topics.json",
                    "summary.json",
                    "activation.json",
                ],
            )
            for folder in ("backfill", "depth-round")
        ],
        (
            "eval/v04/depth-round",
            ["questions.tsv", "search.json", "support.tsv", "support.json", "mcp.json"],
        ),
        (
            "eval/v04/depth-answers",
            ["seal.json", "turns.jsonl", "judgments.tsv", "summary.json"],
        ),
        ("eval/v04/usefulness", ["seal.json", "judgments.tsv", "summary.json"]),
        (
            "eval/v04/feedback",
            [
                "study.json",
                "access.json",
                "clicks.jsonl",
                "report.json",
                "recovery.json",
                "pilot.json",
                "timing.json",
            ],
        ),
        (
            "eval/v04/details",
            [
                "availability.tsv",
                "check-availability.tsv",
                "check-judgments.tsv",
                "check-phrases.jsonl",
                "check-plan.json",
                "check-summary.json",
                "check-verdicts.jsonl",
                "judgments.tsv",
                "plan.json",
                "requests.jsonl",
                "summary.json",
            ],
        ),
        (
            "eval/v04/field",
            [
                "audit.json",
                "by-game.tsv",
                "expansion.tsv",
                "split-retries.tsv",
                "comparisons.jsonl",
                "confirmation.tsv",
                "diagnosis.tsv",
                "validation.tsv",
                "refinement.jsonl",
                "refinement-study.json",
                "admission-study.json",
                "admission.jsonl",
                "admission-validation.tsv",
                "casual-validation.tsv",
                "discussion-sample.json",
                "discussion-review.tsv",
                "chronology-pilot.tsv",
                "chronology.jsonl",
                "chronology-review.tsv",
                "precision-calibration.json",
                "precision-calibration.tsv",
                "precision-study.json",
                "precision.jsonl",
                "precision-test.json",
                "precision-test.tsv",
                "repeatability.json",
                "decisions.tsv",
                "gate-study.json",
                "holds.tsv",
                "receipts.jsonl",
                "sampling.jsonl",
                "source-check.json",
                "seed-apps.json",
                "steam-spot.tsv",
                "view-review.tsv",
            ],
        ),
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
                "field/*.py",
                "first_turn/*.py",
                "deliberate/*.py",
                "validation_writer/*.py",
                "field/*.cjs",
                "field/atlas/*.html",
                "field/atlas/*.css",
                "field/atlas/*.js",
                "report/*.css",
                "report/*.cjs",
                "trial4/*.py",
                "trial4/*.cjs",
                "trial4/*.html",
                "trial4/*.css",
                "trial4/*.js",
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


def _reject_ballot(record):
    # Cover downloaded results, queued submissions and the operator's note export.
    if "pair" in record and "choice" in record and ("notes" in record or "note" in record):
        raise ValueError("Private ballot in public research records")
    return record


def sources():
    entries = {}
    for path in selected():
        key = path.relative_to(ROOT).as_posix()
        if path.resolve() != path:
            raise ValueError(f"Indirect source path {key}")
        data = read(path)
        if (
            key.startswith(("docs/v04/", "eval/v04/", "research/maker_questions/"))
            and key.endswith((".json", ".jsonl"))
            and b'"pair"' in data
            and b'"choice"' in data
        ):
            for row in data.splitlines() if key.endswith(".jsonl") else (data,):
                json.loads(row, object_hook=_reject_ballot)
        entries[key] = data
        # Publish only aliases for files admitted by the archive allowlist.
        if key == ".mcp.studio.json":
            entries[".mcp.json"] = data
        elif key == "STUDIO.md":
            entries["README.md"] = data
    return entries


class GameRow(Record):
    app: int
    genre: str | None = None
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
    writer.writerows([cell(r.get(key)) for key in keys] for r in items)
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
    return tables(entries, pack, edition)


def tables(entries, pack, edition):
    """Exports share stable game and evidence schemas across snapshots."""
    entries["version.json"] = (
        json.dumps(
            dict(dataset=pack.revision, vector_edition=edition, counts=pack.stats()), indent=2
        ).encode()
        + b"\n"
    )
    games = [
        GameRow(
            app=app,
            genre=pack.genres.get(app),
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


def manifest(entries: dict[str, bytes]) -> bytes:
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
                        "docs/v04/trials/sky-post.png",
                        "docs/v03/quick/midnight-noodle-club.png",
                        "eval/diner/assets/scene.png",
                        "eval/diner/assets/hero.png",
                        "eval/diner/assets/cards.png",
                        "eval/diner/web/scene.webp",
                        "eval/diner/web/hero.webp",
                        "eval/diner/web/cards.webp",
                        "eval/v04/trials/assets/sky.png",
                        "eval/v04/trials/assets/ship.png",
                        "eval/v04/trials/assets/cards.png",
                        "eval/v04/trials/web/sky.webp",
                        "eval/v04/trials/web/ship.webp",
                        "eval/v04/trials/web/cards.webp",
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
