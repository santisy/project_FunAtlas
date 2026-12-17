"""Opt-in FunAtlas stdio server with local evidence search and optional metered briefs."""

import argparse
import os
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path

from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError

from ..config import Settings
from ..flash import Flash
from . import design_mcp, gateway, release, statement_index
from .design_model import DesignModel
from .engine import Call, Prior
from .evidence_brief import Brief, Hosted, Local, hosted, local
from .evidence_search import Finder
from .mcp import READ
from .notices import notice
from .revisions import enable


def server(
    lib: release.SnapshotLibrary, index: Path, model: Call | None = None
) -> MCPServer[list[Prior]]:
    finder = Finder(lib, statement_index.load(index, lib.pack))
    mcp = gateway.server(lib, model)

    @mcp.tool(annotations=READ)
    def gather_player_evidence(ctx: Context[list[Prior]], question: Local) -> Brief:
        """Search public player reports locally. Supply question.query, optional genre, app, channel and up to two short search probes for different experiences. Follow up using the same query, a specific gap and previous set to the last inspect_evidence request. No model API. Rank indicates retrieval order only."""
        gateway._check_arguments(ctx, {"question"})
        try:
            return local(finder, question)
        except ValueError as error:
            raise ToolError(notice(error)) from None

    if model is not None:
        paid = model

        def research(ctx: Context[list[Prior]], question: Hosted, *, write: bool) -> Brief:
            gateway._check_arguments(ctx, {"question"})
            try:
                return hosted(finder, question, paid, synthesize=write)
            except ValueError as error:
                raise ToolError(notice(error)) from None
            except RuntimeError:
                raise ToolError(
                    "Hosted research paused. Check the local usage ledger before retrying. Local search is still available."
                ) from None

        @mcp.tool(annotations=design_mcp.LIVE)
        def prepare_player_brief(ctx: Context[list[Prior]], question: Hosted) -> Brief:
            """Select up to eight released player accounts for your own analysis. Metered. The public-safe question and released candidate statements go to DeepSeek Flash for search and selection only, up to three calls. Use mode account, design or contrast. Use strategy locate for a known detail, explore for alternative explanations. Read observations independently. Use gather_player_evidence with the returned inspect_evidence as previous and a gap to challenge the set locally."""
            return research(ctx, question, write=False)

        @mcp.tool(annotations=design_mcp.LIVE)
        def consult_player_evidence(ctx: Context[list[Prior]], question: Hosted) -> Brief:
            """Experimental. Sends the public-safe question and released statements to DeepSeek Flash. Metered, up to five calls. Set mode to account for a personal event, design for a proposal and test, or contrast for conflicting experiences. Use strategy locate for known details. Check the selected observations and limitations before acting. Use gather_player_evidence to challenge a gap locally."""
            return research(ctx, question, write=True)

    return mcp


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--index",
        required=True,
        type=Path,
        help="Verified statement matrix for the pinned v0.5 release",
    )
    parser.add_argument(
        "--allow-flash", action="store_true", help="Enable metered tools for shareable inputs"
    )
    options = parser.parse_args()
    if options.allow_flash and os.environ.get("FUNATLAS_UPDATE"):
        parser.error("Use the public release alone for hosted briefs.")
    with release.open_snapshot(Settings()) as lib, ExitStack() as stack:
        active = replace(lib, reviews=enable(lib).reviews)
        model = DesignModel(stack.enter_context(Flash())) if options.allow_flash else None
        server(active, options.index, model).run(transport="stdio")


if __name__ == "__main__":
    main()
