"""Run in a clean Git archive, with the changed library, an offline encoder and a private database."""

import argparse
import re
import shutil
from contextlib import contextmanager
from pathlib import Path

from research.maker_workflows.engine import check_suite
from research.maker_workflows.synthesis.check import tree as clean_base

ROOT = Path("research/maker_workflows")
PATTERNS = (
    "test_architecture_*.py",
    "test_handbook_*.py",
    "test_interaction_*.py",
    "test_research_*.py",
    "test_player_filters.py",
    "test_decision_changes.py",
    "test_project_notes.py",
    "test_verdict_*.py",
    "test_revision_history*.py",
    "test_action_tradeoffs.py",
    "test_maker_lab*.py",
    "test_witness_audit.py",
    "test_reading_cost*.py",
    "test_query_forms*.py",
    "test_set_coverage*.py",
    "test_vector_backends*.py",
    "test_change_pairs*.py",
    "test_case_*.py",
    "test_scope_routing*.py",
    "test_decision_questions*.py",
    "test_compact_search*.py",
    "test_review_roles.py",
    "test_score_card.py",
    "test_reader_signals.py",
)


def sources():
    for folder in (
        "architecture",
        "interaction",
        "conditions",
        "decisions",
        "verdict",
        "revision_history",
        "relations",
        "action_tradeoffs",
        "trace_repair",
        "maker_lab",
        "witness_audit",
        "technical_record",
        "set_coverage",
        "query_forms",
        "reading_cost",
        "focus_alignment",
        "vector_backends",
        "change_pairs",
        "paired_search",
        "scope_routing",
        "decision_questions",
        "query_runtime",
        "review_roles",
        "score_card",
        "readiness",
        "eligibility",
    ):
        for f in sorted((ROOT / folder).iterdir()):
            if f.name == "desk" or f.suffix in {
                ".py",
                ".md",
                ".js",
                ".cjs",
                ".css",
                ".html",
                ".json",
                ".tsv",
                ".psv",
                ".mjs",
                ".patch",
                ".txt",
            }:
                yield f
    for pattern in PATTERNS:
        yield from sorted(Path("tests/studio").glob(pattern))


@contextmanager
def tree():
    with clean_base() as archive:
        for f in sources():
            if not f.is_file() or f.is_symlink():
                raise ValueError("Unexpected source")
            target = archive / f
            target.parent.mkdir(exist_ok=True, parents=True)
            shutil.copy2(f, target)
        yield archive


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("label")
    args = ap.parse_args()
    if not re.fullmatch("[a-z0-9-]{1,42}", args.label):
        raise ValueError("Expected a run label")
    with tree() as cwd:
        check_suite.run("suite-" + args.label, ["tests/studio"], cwd=cwd, coverage=True)
