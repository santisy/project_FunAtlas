"""Local public player research with an optional, single-call shortlist for the maker."""

import argparse
import os
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path
from typing import Any

from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError

from ..config import Settings
from ..flash import Flash
from . import (
    choice_mcp,
    design_challenge,
    design_mcp,
    evidence_reader,
    gateway,
    player_panel,
    release,
    statement_index,
)
from .design_model import DesignModel
from .engine import Call, Prior
from .evidence_brief import Brief, Calls, Local, brief, local
from .evidence_search import Finder, Question, Search, independent
from .mcp import READ
from .notices import notice
from .revision_types import snapshot
from .revisions import enable


def offer(finder: Finder, question: Question, found: Search) -> tuple[list[str], dict[str, Any]]:
    # One panel with the same order as the free local preview, capped by the provider input limit.
    return evidence_reader.selector(
        finder.lib.pack, question, replace(found, pool=found.contextual)
    )


def shortlist(finder: Finder, question: Question, model: Call) -> Brief:
    state = snapshot(finder.lib)
    result = finder.find(question, state)
    if not result.contextual:
        return brief(
            finder,
            question,
            result,
            state,
            [],
            limitations=["No accessible player reports in this search."],
        )
    offered, body = offer(finder, question, result)
    session = Calls(model)
    response = session.read("locate", body)
    try:
        selected, _ = evidence_reader.select(response, offered)
    except ValueError:
        selected = []
        session.issues.append("Selection failed validation. Displaying the original search order.")
    keys = independent(finder.lib.pack, [*selected, *result.contextual])[: evidence_reader.WINDOW]
    if not selected and not session.issues:
        session.issues.append("No report was singled out. Displaying the original search order.")
    # The marker means shortlisted, never accepted as direct evidence.
    session.issues.append(
        "Selected marks a suggested report. Remaining rows are alternatives. Check the conditions before relying on a source."
    )
    response_page = brief(
        finder,
        question,
        result,
        state,
        keys,
        receipts=session.receipts,
        inspected=len(offered),
        limitations=session.issues,
    )
    flagged = [
        o.model_copy(update={"selected": o.key in selected}) for o in response_page.observations
    ]
    return response_page.model_copy(update={"observations": flagged})


def server(
    lib: release.SnapshotLibrary, index: Path, model: Call | None = None
) -> MCPServer[list[Prior]]:
    finder = Finder(lib, statement_index.load(index, lib.pack))
    service = gateway.server(lib, None)
    service.remove_tool("consult_design")
    player_panel.register(service, finder)
    design_challenge.register(service, finder)
    choice_mcp.register(service)

    @service.tool(annotations=READ)
    def gather_player_evidence(ctx: Context[list[Prior]], question: Local) -> Brief:
        """Read up to eight public player accounts locally. Ask about an interaction with query and optional genre, app or channel. To challenge, provide previous from the prior inspect_evidence plus a gap naming what was missing. No model calls."""
        gateway._check_arguments(ctx, {"question"})
        try:
            return local(finder, question)
        except ValueError as exc:
            raise ToolError(notice(exc)) from None

    if model is not None:
        live = model

        @service.tool(annotations=design_mcp.LIVE)
        def locate_player_reports(ctx: Context[list[Prior]], question: Question) -> Brief:
            """One metered selection call to DeepSeek Flash, using the shareable question and up to 32 public player reports. Intended for a specific event or player reaction. No generated answer or search history. Read the suggested observations and their limits, then inspect the source. No suitable match is guaranteed."""
            gateway._check_arguments(ctx, {"question"})
            try:
                return shortlist(finder, question, live)
            except ValueError as exc:
                raise ToolError(notice(exc)) from None
            except RuntimeError:
                raise ToolError(
                    "Selection could not be verified. Check the usage ledger before retrying. Local search is still available."
                ) from None

    return service


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", required=True, type=Path, help="Verified v0.5 statement matrix")
    parser.add_argument(
        "--allow-flash",
        action="store_true",
        help="Enable one metered selection call per locate request",
    )
    args = parser.parse_args()
    if args.allow_flash and os.environ.get("FUNATLAS_UPDATE"):
        parser.error("Use the public edition alone with hosted selection.")
    with release.open_snapshot(Settings()) as lib, ExitStack() as stack:
        active = replace(lib, reviews=enable(lib).reviews)
        model = DesignModel(stack.enter_context(Flash())) if args.allow_flash else None
        server(active, args.index, model).run(transport="stdio")


if __name__ == "__main__":
    main()
