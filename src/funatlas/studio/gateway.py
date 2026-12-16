"""Dispatch the design stdio service without changing the earlier release entry points."""

import os
from collections import Counter
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path
from typing import Literal

from mcp.server import MCPServer

from ..config import Settings
from ..flash import Flash
from . import design_mcp, release
from .design_evidence import channel_of
from .design_model import DesignModel
from .engine import Call, Prior
from .mcp import READ
from .sources import Digest, Record


class DatasetStatus(Record):
    version: Literal["v05"]
    edition: Digest
    dataset: Digest
    retrieval: Literal["text", "vectors_and_text"]
    catalog: int
    titles_with_evidence: int
    sources: int
    sources_by_channel: dict[str, int]
    searchable: int
    records_by_channel: dict[str, int]
    highlights: int
    guidance: str


def server(
    lib: release.SnapshotLibrary,
    model: Call | None,
    *,
    experimental_review: bool = False,
    handoff: Path | None = None,
) -> MCPServer[list[Prior]]:
    mcp = design_mcp.server(lib, model, experimental_review=experimental_review, handoff=handoff)
    pack = lib.pack
    status = DatasetStatus(
        version="v05",
        edition=lib.edition,
        dataset=pack.revision,
        retrieval="vectors_and_text" if lib.encoder is not None else "text",
        catalog=len(pack.catalog),
        titles_with_evidence=len(set(pack.apps.values())),
        sources=len(pack.sources),
        sources_by_channel=Counter(source.channel for source in pack.sources.values()),
        searchable=len(pack.apps),
        records_by_channel=Counter(channel_of(pack, key) for key in pack.apps),
        highlights=len(lib.highlights),
        guidance=(
            "Counts describe the pinned public index before project filters. Sources count "
            "documents separately from catalog entries. Searchable records include store leads "
            "and exclude study plans. Highlights mark phrases within a single review and add "
            "no observations. Use inspect_evidence to read the complete note and its limits."
        ),
    )

    @mcp.tool(annotations=READ)
    def dataset_status() -> DatasetStatus:
        """Check the installed edition, dataset revision, retrieval mode and public coverage."""
        return status

    return mcp


def main() -> None:
    if release.configured_version() != "v05":
        design_mcp.main()
        return

    from .revisions import enable

    with release.open_snapshot(Settings()) as lib, ExitStack() as stack:
        configured = replace(
            lib,
            reviews=enable(lib).reviews,
            evidence_preview=os.getenv("FUNATLAS_EVIDENCE_PREVIEW") == "1",
        )
        model = None
        if os.environ.get("DEEPSEEK_API_KEY", "").strip():
            model = DesignModel(stack.enter_context(Flash()))
        handoff = os.getenv("FUNATLAS_AUTHORIZED_REPORT")
        server(
            configured,
            model,
            experimental_review=os.getenv("FUNATLAS_EXPERIMENTAL_REVIEW") == "1",
            handoff=Path(handoff) if handoff else None,
        ).run(transport="stdio")


if __name__ == "__main__":
    main()
