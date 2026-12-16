"""Export the checked dataset, browser comparison and source without network access."""

import argparse
import json
import re
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from funatlas.encoder_assets import MODEL_REV
from funatlas.studio.fieldwork import FIELD, expanded_pack
from funatlas.studio.indexing import edition_id
from funatlas.studio.records import ChangeLink, ViewLink
from funatlas.studio.updates import apply

from .field import atlas, depth_mcp, depth_search
from .field.admission_study import verify as verify_admission
from .field.audit import PUBLIC, audit, require
from .field.backfill import DEST as ADDITIONS
from .field.backfill_audit import audit as verify_additions
from .field.contrast_reviews import FOLDER as CONTRAST
from .field.contrast_reviews import review as verify_readings
from .field.depth_audit import audit as verify_depth
from .field.depth_audit import check_activation
from .field.depth_round import DEST as DEPTH
from .field.gate_study import verify
from .field.loop_audit import FILES as LOOP_FILES
from .field.loop_audit import verify as verify_loops
from .field.reading import PLANS, add_context
from .field.refinement_study import verify as verify_refinement
from .field.table_check import check as check_tables
from .field.wiki_rules import report as wiki_report
from .isolation import ROOT
from .package import BLOCK, archive, manifest, read, sources, tables, tabulate
from .trial4.delivery import verify_release as verify_delivery
from .trial4.release import verify_release
from .trial4.site import pair
from .v4_feedback import verify_public as verify_feedback
from .wiki_assessment import verify as verify_wiki_sample

VERSION = "FunAtlas-v0.4"
DOC = ROOT / "docs/v04"
WIKI = ROOT / "eval/v04/wiki"


def archive_guide(text: str, entries: dict[str, bytes]) -> bytes:
    """Keep the checkout and downloadable data guide navigable from their own roots."""
    routes = {
        "../../src/funatlas/data/field/rules.jsonl": "wiki/rules.jsonl",
        "../../src/funatlas/data/field/": "field/",
        "../../eval/v04/field/": "audit/",
        "../../eval/v04/wiki/": "wiki/",
        "../../eval/v04/casual/": "discovery/",
        "../../eval/v04/contrast/": "readings/",
        "../../eval/v04/backfill/": "supplement/",
        "../../eval/v04/depth-round/": "depth-round/",
        **{name: "context/docs/v04/" + name for name in PLANS},
        "wiki-notice.md": "wiki/NOTICE.md",
    }
    for prefix, target in routes.items():
        text = text.replace("](" + prefix, "](" + target)
    for href in re.findall(r"\]\(([^)]+)\)", text):
        require(href.startswith("https://") or href in entries, f"Missing data link {href}")
    return text.encode()


def verified_wiki(field: Path) -> dict[str, bytes]:
    """Preserve the independent assessment and attribution wherever the rules travel."""
    checked = wiki_report(
        field,
        refs=WIKI / "references.jsonl",
        audit_dir=WIKI,
        holds=WIKI / "validation.tsv",
    )
    require(checked == json.loads(read(WIKI / "audit.json")), "Changed Wiki audit")
    sample = verify_wiki_sample()["overall"]
    require(
        sample["held"] == checked["decisions"].get("editorial", 0)
        and sample["rules"] == checked["reviewed"],
        "Unreconciled Wiki review",
    )
    entries = {
        "wiki/" + name: read(WIKI / name)
        for name in (
            "references.jsonl",
            "context.jsonl",
            "coverage.json",
            "audit.json",
            "verification.jsonl",
            "validation.tsv",
            "validation.json",
            "audit-plan.json",
            "source-cards.jsonl",
            "source-seal.json",
        )
    }
    entries["wiki/rules.jsonl"] = read(field / "rules.jsonl")
    entries["wiki/NOTICE.md"] = read(DOC / "wiki-notice.md")
    return entries


def dataset(field: Path = FIELD, root: Path = PUBLIC):
    """Keep CSV index columns useful on their own, with a full evidence ledger alongside."""
    pack = expanded_pack(field)
    entries = {}
    tables(entries, pack, edition_id(pack, MODEL_REV))
    entries.update(verified_wiki(field))
    for name in (
        "manifest.json",
        "observations.jsonl",
        "screening.json",
        "taxonomy.json",
        "catalog.jsonl",
        "views.jsonl",
        "view-assessments.json",
        "timeline.jsonl",
    ):
        entries["field/" + name] = read(field / name)
    verify_loops()
    for name in (
        "candidates.jsonl",
        "catalog.jsonl",
        "facets.json",
        "screened.tsv",
        "forum-summary.json",
        "loop-audit.json",
        *LOOP_FILES,
    ):
        entries["discovery/" + name] = read(ROOT / "eval/v04/casual" / name)
    tabulate(entries, "contrasts", pack.views, ViewLink)
    verify_readings(pack)
    for name in (
        "seal.json",
        "cosines.json",
        "judgments.tsv",
        "summary.json",
        "followup.tsv",
        "review.json",
    ):
        entries["readings/" + name] = read(CONTRAST / name)
    original = verify_additions(pack=pack)
    _, first, second, _ = verify_depth(original=original)
    check_activation(json.loads(read(ADDITIONS / "activation.json")), first)
    check_activation(json.loads(read(DEPTH / "activation.json")), first, second)
    combined = apply(apply(original[0], first), second).pack
    depth_search.verify((pack, combined))
    depth_mcp.verify(combined)
    for name in ("questions.tsv", "search.json", "support.tsv", "support.json", "mcp.json"):
        entries["depth-round/" + name] = read(DEPTH / name)
    for name in (
        "selection.json",
        "selection.sha256",
        "ledger.jsonl",
        "seal.json",
        "review.tsv",
        "topics.json",
        "summary.json",
        "update.json",
        "activation.json",
    ):
        entries["supplement/" + name] = read(ADDITIONS / name)
        entries["depth-round/" + name] = read(DEPTH / name)
    tabulate(entries, "timeline", pack.timeline, ChangeLink)
    stats = json.loads(read(root / "audit.json"))
    require(stats["revision"] == pack.revision, "Mismatched data release")
    entries["audit/audit.json"] = read(root / "audit.json")
    for name in ("yield_report.py", "lineage.py", "expansion.py", "table_check.py"):
        entries["audit/" + name] = read(ROOT / "scripts/studio/field" / name)
    for name, expected in stats["files"].items():
        entry = read(root / name)
        require(sha256(entry).hexdigest() == expected, "Audit files changed")
        entries["audit/" + name] = entry
    add_context(entries)
    entries["README.md"] = archive_guide(read(DOC / "data.md").decode(), entries)
    check_tables(entries.__getitem__, schemas=True, updates=True)
    return entries


def trial_artifacts(drafts: Path, stats):
    from research.maker_questions import coverage, prospect_score, reader

    from . import (
        followup_check,
        reference_limits,
        reference_release,
        v4_index,
        v4_latency,
        v4_plans,
        v4_statistics,
    )
    from .deliberate.release import verify_release as verify_deliberate
    from .field import depth_answers_score
    from .first_turn.release import verify_release as verify_first_turn
    from .v4_report import build as report
    from .v4_report import verify_browsers
    from .validation_writer.release import verify_release as verify_validation

    explorer = atlas.verified_file(atlas.build(stats), stats["revision"])
    verify_feedback()
    trials = verify_release()
    verify_delivery()
    html, _ = pair()
    checks = [r["offlineSHA"] for r in trials["browsers"].values()]
    require(checks and set(checks) == {sha256(html.encode()).hexdigest()}, "Page changed after QA")
    source = sources()
    pack = expanded_pack()
    reference_release.verify(pack)
    editions = depth_search.editions()
    depth_answers_score.verify(editions_pair=editions)
    maker_study = reader.build(reader.HERE, packs=editions)
    coverage_csv = coverage.encode_csv(list(coverage.rows(*editions)))
    require(not BLOCK.search(maker_study), "Review the maker study for unsafe output")
    require(
        prospect_score.score() == json.loads(read(prospect_score.OUTPUT)),
        "Changed passage reading",
    )
    reference_limits.verify(pack)
    followup_check.verify(pack)
    verify_first_turn(pack, source)
    verify_deliberate(pack, source)
    verify_validation(pack, source)
    v4_index.verify_record(pack, json.loads(source["docs/v04/index.json"]))
    v4_statistics.verify_record(pack, json.loads(source["docs/v04/statistics.json"]))
    v4_plans.verify(pack, json.loads(source["docs/v04/plans.json"]))
    v4_latency.verify_record(json.loads(source["docs/v04/latency.json"]), expanded=pack)
    markdown, article = report(stats, source)
    verify_browsers(article, stats["revision"], source)
    archive(drafts, "source", source, version=VERSION)
    require(not BLOCK.search(html), "Review the offline page for unsafe output")
    (drafts / (VERSION + ".html")).write_text(html)
    (drafts / atlas.FILE).write_bytes(explorer)
    (drafts / (VERSION + "-report.md")).write_bytes(markdown)
    (drafts / (VERSION + "-report.html")).write_bytes(article)
    (drafts / (VERSION + "-maker-study.html")).write_text(maker_study)
    (drafts / (VERSION + "-coverage.csv")).write_bytes(coverage_csv)


def release(out: Path, *, data_only=False):
    if out.exists():
        raise FileExistsError("Choose a fresh output directory")
    verify()
    verify_admission()
    verify_refinement()
    stats = audit()
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as folder:
        drafts = Path(folder) / "artifacts"
        drafts.mkdir()
        archive(drafts, "data", dataset(), version=VERSION)
        if not data_only:
            trial_artifacts(drafts, stats)
        sums = manifest({p.name: p.read_bytes() for p in drafts.iterdir()})
        (drafts / (VERSION + "-SHA256SUMS.txt")).write_bytes(sums)
        drafts.rename(out)
    print("Wrote verified pack", stats["revision"], "to", out)
    print(sums.decode(), end="")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--data-only", action="store_true", help="Export only the audited dataset")
    args = parser.parse_args()
    release(args.out, data_only=args.data_only)
