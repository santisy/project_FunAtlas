"""Keep sealed research plans byte-for-byte readable in the standalone data archive."""

import posixpath
import re

from ..isolation import ROOT
from ..package import read
from .audit import require

PLANS = (
    "backfill-plan.md",
    "catalog-plan.md",
    "contrast-plan.md",
    "depth-round-plan.md",
    "depth-search-plan.md",
    "expansion-plan.md",
)

# Only this allowlist can add files. A Markdown link can never authorize a filesystem read.
CONTEXT = (
    *(f"docs/v04/{name}" for name in PLANS),
    "docs/v04/admission.md",
    "docs/v04/casual-discovery.md",
    "docs/v04/community.md",
    "docs/v04/precision-plan.md",
    "docs/v04/wiki.md",
    "eval/v04/reference/questions.tsv",
    "scripts/studio/casual_catalog_release.py",
    "scripts/studio/casual_catalog_rules.py",
    "scripts/studio/casual_discovery.py",
    "scripts/studio/community_validation.py",
    "scripts/studio/discover.py",
    "scripts/studio/field/contrasts.py",
    "scripts/studio/field/depth_questions.py",
    "scripts/studio/field/selection.py",
    "scripts/studio/field/wiki_rules.py",
    "scripts/studio/wiki.py",
    "scripts/studio/wiki_api.py",
    "scripts/studio/wiki_assessment.py",
    "scripts/studio/wiki_context.py",
    "scripts/studio/wiki_sections.py",
    "src/funatlas/embedding.py",
    "src/funatlas/studio/perspectives.py",
    "src/funatlas/studio/wiki.py",
)


def add_context(entries: dict[str, bytes]) -> None:
    """Mirror the plans' relative paths and reuse already verified tables for their links."""
    public = {name: read(ROOT / name) for name in CONTEXT}
    for source, folder in (("field", "audit"), ("casual", "discovery"), ("wiki", "wiki")):
        for path, data in entries.items():
            if path.startswith(folder + "/") and path.endswith((".tsv", ".json", ".jsonl")):
                public["eval/v04/" + source + "/" + path.removeprefix(folder + "/")] = data
    for name in CONTEXT:
        entries["context/" + name] = public[name]
        if name.endswith(".md"):
            for href in re.findall(r"\]\(([^)]+)\)", public[name].decode()):
                if href.startswith(("https://", "#")):
                    continue
                target = posixpath.normpath(
                    posixpath.join(posixpath.dirname(name), href.split("#")[0])
                )
                require(target in public, f"Missing data context for {name} link {href}")
                entries["context/" + target] = public[target]
