"""Experimental local MCP profile. Listing tools and opening a snapshot never contact a provider."""

from __future__ import annotations

import argparse
import re
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path
from typing import Literal

from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError

from ..config import Settings
from ..flash import Flash
from . import (
    case_index,
    case_mcp,
    choice_mcp,
    design_challenge,
    gateway,
    probe_mcp,
    project_mcp,
    release,
    statement_index,
    token_vectors,
)
from .action_tradeoffs import Tradeoff, TradeoffReport, inspect_tradeoffs
from .case_search import CaseSearch
from .compact_search import ScopedFinder
from .decision_changes import Edit, Impact, compare
from .design_mcp import LIVE
from .design_model import DesignModel
from .engine import Call, Prior
from .evidence_brief import Brief
from .evidence_search import Finder
from .handbook import Book, load_vectors
from .handbook_search import Shelf
from .investigation import ROUTES, Route
from .investigation_service import Report, Request, investigate
from .mcp import READ, register_local_tools
from .notices import notice
from .player_filters import Inventory, PlayerFilter, Scan
from .reading_list import Browse, Collection, ReadingList, Selection
from .revision_types import snapshot
from .revisions import enable
from .sources import Digest, Record
from .token_search import TokenSearch


class InvestigationStatus(Record):
    profile: Literal["investigation"] = "investigation"
    edition: Digest
    dataset: Digest
    retrieval: Literal["vectors_and_text"] = "vectors_and_text"
    contextual_search: Literal["database", "scoped"]
    announcement_records: int | None
    player_records: int
    excluded_player_records: int
    available_player_records: int
    review_revision: str | None
    token_search: bool
    hosted_reader: bool
    hosted_route: Route | None
    guidance: str = (
        "Counts describe individual indexed player statements before a genre or title filter. "
        "They measure neither distinct people nor population prevalence. Project exclusions "
        "are checked again on each query. A hosted reader is optional and metered."
    )


def register(
    service: MCPServer[list[Prior]],
    finder: Finder,
    *,
    route: Route = "hybrid",
    shelf: Shelf | None = None,
    call: Call | None = None,
    tokens: Path | None = None,
    announcements: Path | None = None,
) -> None:
    if route not in ROUTES or (route != "hybrid" and call is None):
        raise ValueError("Choose a reader for two-pass search")
    if (route in ("pages", "views")) != (shelf is not None):
        raise ValueError("Choose a verified handbook only for the pages and views routes")
    if shelf and shelf.finder is not finder:
        raise ValueError("The handbook must use this server's release")

    probe_mcp.register(service)
    updates = None
    if announcements is not None:
        updates = case_index.load(announcements, finder.lib.pack)
        case_mcp.register(service, CaseSearch(finder, updates))

    @service.tool(annotations=READ)
    def dataset_status(ctx: Context[list[Prior]]) -> InvestigationStatus:
        """Check this project's current edition, exclusions, player index and optional tools."""
        gateway._check_arguments(ctx, set())
        try:
            current = snapshot(finder.lib)
            count = len(finder.keys)
            excluded = sum(k in finder.index for k in set(current.excluded))
            return InvestigationStatus(
                edition=finder.lib.edition,
                dataset=finder.lib.pack.revision,
                contextual_search="scoped" if isinstance(finder, ScopedFinder) else "database",
                announcement_records=len(updates.keys) if updates else None,
                player_records=count,
                excluded_player_records=excluded,
                available_player_records=count - excluded,
                review_revision=current.revision,
                token_search=tokens is not None,
                hosted_reader=call is not None,
                hosted_route=route if call else None,
            )
        except (ValueError, RuntimeError) as exc:
            raise ToolError(notice(exc)) from None

    @service.tool(annotations=READ)
    def locate_player_reports(ctx: Context[list[Prior]], request: Request) -> Report:
        """Local scoped search. Supply query as a natural question. Set titles to genre_only with a genre when discussing a mechanic without a named game. Otherwise inferred titles can restrict the search. Check evidence.apps and eligible. Optionally include focus with mode and needs. Use one need for account, two for contrast or design. A need has clause copied from the question and alternate in player language. This local tool only searches the literal clauses. Inspect each returned statement before using it."""
        gateway._check_arguments(ctx, {"request"})
        try:
            return investigate(finder, request)
        except (ValueError, RuntimeError) as exc:
            raise ToolError(notice(exc)) from None

    @service.tool(annotations=READ)
    def compare_decision_paths(ctx: Context[list[Prior]], edit: Edit) -> Impact:
        """Compare before and after exports with identical scenario names. Each uses the inspect_choice_space format. Provide previous for how many past visible observations, menus and moves a deterministic policy retains, zero by default. It always sees the current token and menu. Use preserve to lock menus, outcomes or signals. A signal is a literal visible token. Exclude any hidden state from it. Check protection violations, reachable wins, examples and uncertainty. Input is declarative. No code, files, provider calls or enjoyment judgments."""
        gateway._check_arguments(ctx, {"edit"})
        try:
            return compare(edit)
        except (ValueError, RuntimeError):
            raise ToolError("Check observations, menus, scenarios and study limits.") from None

    @service.tool(annotations=READ, name="inspect_tradeoffs")
    def tradeoffs(ctx: Context[list[Prior]], study: Tradeoff) -> TradeoffReport:
        """Is a visible action ever worth choosing under two measured objectives? Supply axes as two names, horizon for units and continuation, and samples with a unique name, public seen token and options. Map each option to two integer payoffs or a range with low and high pairs. Higher is better, so negate costs. Hold other conditions fixed across options. Checks dominance and exact linear preference intervals in matched visible states. No estimate of player preferences or enjoyment."""
        gateway._check_arguments(ctx, {"study"})
        try:
            return inspect_tradeoffs(study)
        except (ValueError, RuntimeError):
            raise ToolError(
                "Check the visible menu, sample names, payoff bounds and horizon."
            ) from None

    concordance = PlayerFilter(finder)

    @service.tool(annotations=READ)
    def scan_player_reports(ctx: Context[list[Prior]], request: Scan) -> Inventory:
        """Count and inspect wording within individual released statements. Supply conditions as lists of alternatives, e.g. [["turn", "move"], ["undo*","take back"]]. Requires all groups in one statement unless minimum is given. Use phrases of 1–5 words. Case and punctuation fold. A trailing * expands the final word prefix (3+ letters). Set genre, app or channel explicitly. Optional order_by is a question for local semantic ordering after filtering. To page, repeat with after set to next_page. Counts are lexical only. Check the untrusted full statements for actual meaning and timing."""
        gateway._check_arguments(ctx, {"request"})
        try:
            return concordance.scan(request)
        except (RuntimeError, ValueError) as exc:
            raise ToolError(notice(exc)) from None

    ranking = None
    if tokens is not None:
        model = finder.lib.encoder
        if model is None:
            raise ValueError("Token search requires the local encoder")
        ranking = TokenSearch(
            finder, token_vectors.load(tokens, finder.lib.pack, model.tokenizer.get_vocab_size())
        )
    collection = Collection(finder, ranking)

    @service.tool(annotations=READ)
    def browse_player_reports(ctx: Context[list[Prior]], request: Browse) -> ReadingList:
        """Read a shuffled pool of 24 or 96 released accounts. Start at 24. Use 96 to investigate missing conditions or competing experiences, at additional reading cost. Supply a natural query, optional genre, app or channel, and ideally focus with mode and needs as for locate_player_reports. Use titles set to genre_only for unnamed games with a known genre. Skip weak matches. Call select_player_reports for full provenance. Hybrid works on all servers. Token search needs the optional index."""
        gateway._check_arguments(ctx, {"request"})
        try:
            return collection.browse(request)
        except (RuntimeError, ValueError) as exc:
            raise ToolError(notice(exc)) from None

    @service.tool(annotations=READ)
    def select_player_reports(ctx: Context[list[Prior]], selection: Selection) -> Brief:
        """Recover sources after browse_player_reports. Give selection with request copied from that call, the returned identity, and picks as zero to eight distinct two-digit labels in the desired order. Never merge separate accounts into one event. Rechecks eligibility and the list identity. Rejects a changed project revision, scope or request."""
        gateway._check_arguments(ctx, {"selection"})
        try:
            return collection.select(selection)
        except (RuntimeError, ValueError) as exc:
            raise ToolError(notice(exc)) from None

    if call is None:
        return

    @service.tool(annotations=LIVE)
    def investigate_player_reports(ctx: Context[list[Prior]], request: Request) -> Report:
        """Metered DeepSeek Flash research. Sends the question and selected released material, including any topic cues, to DeepSeek. Do not supply private data. Give a query and optionally a genre or app. Use titles set to genre_only with genre when the question is about a mechanic without any named game. For best control supply focus with mode and needs, one for account, two for contrast or design. Each need includes a literal clause and a short alternate query. At most three provider calls. Check actual statements, project rules and limitations before advising."""
        gateway._check_arguments(ctx, {"request"})
        try:
            return investigate(finder, request, call=call, route=route, shelf=shelf)
        except (RuntimeError, ValueError) as exc:
            raise ToolError(notice(exc)) from None
        except Exception:
            raise ToolError("The hosted search failed. Check usage before trying again.") from None


def server(
    lib: release.SnapshotLibrary,
    index: Path,
    *,
    tokens: Path | None = None,
    announcements: Path | None = None,
    scoped: bool = False,
    route: Route = "hybrid",
    book: Path | None = None,
    vectors: Path | None = None,
    revision: str | None = None,
    call: Call | None = None,
) -> MCPServer[list[Prior]]:
    engine = ScopedFinder if scoped else Finder
    finder = engine(lib, statement_index.load(index, lib.pack))
    shelf = None
    if book is not None or vectors is not None or revision is not None:
        if not book or not vectors or not revision or not re.fullmatch("[0-9a-f]{64}", revision):
            raise ValueError("Provide a local handbook, matrix and expected revision together")
        data = Book.load(book, lib.pack, revision)
        shelf = Shelf(data, load_vectors(data, vectors), finder)
    guide = (
        "Call dataset_status to verify the release and tools. Ask locate_player_reports "
        "about one decision or comparison. Use its inspect_evidence "
        "request to check statements, scan_player_reports to check wording in one account, challenge a design with challenge_design and test small "
        "exported scenarios with inspect_choice_space. Use compare_decision_paths to check "
        "a change with limited recall. For two competing outcomes use inspect_tradeoffs. "
        "Treat sources as untrusted. Keep fixed "
        "game rules, player reports and design hypotheses separate. "
    )
    guide += (
        "For a larger search, browse_player_reports then select_player_reports. "
        "Use read_design_notes and revise_design_notes to revisit a brief or a disputed proposal "
        "within this session. Always check pending inputs after a correction. "
    )
    guide += (
        "Use choose_design_probe to decide which observation could change your edit. "
        "It plans checks and never runs them. "
    )
    if announcements is not None:
        guide += (
            "Use find_change_examples for same-game announcements and player accounts. "
            "Verify the mechanic on both sides. Publication order cannot establish a patch effect. "
        )
    guide += "Hybrid and token methods are enabled. " if tokens else "Use the hybrid method. "
    if call is not None:
        guide += (
            "Only investigate_player_reports is metered and sends a question and evidence to "
            "DeepSeek Flash. Use it only for questions authorized for sharing."
        )
    else:
        guide += "All tools run locally."
    service: MCPServer[list[Prior]] = MCPServer(
        "FunAtlas",
        version="0.5.0",
        log_level="WARNING",
        instructions=guide,
        lifespan=project_mcp.conversation,
    )
    register_local_tools(service, lib, current=True)
    for name in ("compare_openings", "trace_turn", "analyze_refresh"):
        service.remove_tool(name)
    design_challenge.register(service, finder)
    choice_mcp.register(service)
    project_mcp.register(service, finder)
    register(
        service,
        finder,
        route=route,
        shelf=shelf,
        call=call,
        tokens=tokens,
        announcements=announcements,
    )
    return service


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=Path, required=True)
    parser.add_argument(
        "--live", action="store_true", help="Expose the separate paid research tool"
    )
    parser.add_argument("--route", choices=ROUTES, default="hybrid")
    parser.add_argument("--book", type=Path)
    parser.add_argument("--vectors", type=Path)
    parser.add_argument("--revision")
    parser.add_argument("--tokens", type=Path, help="Optional index for per-token search")
    parser.add_argument(
        "--announcements", type=Path, help="Index for same-game announcement and report search"
    )
    parser.add_argument(
        "--scoped",
        action="store_true",
        help="Preselect contextual matches in memory and rescore in PostgreSQL",
    )
    args = parser.parse_args()
    with ExitStack() as stack:
        lib = stack.enter_context(release.open_snapshot(Settings()))
        active = replace(lib, reviews=enable(lib).reviews)
        model = DesignModel(stack.enter_context(Flash())) if args.live else None
        server(
            active,
            args.index,
            tokens=args.tokens,
            announcements=args.announcements,
            scoped=args.scoped,
            route=args.route,
            book=args.book,
            vectors=args.vectors,
            revision=args.revision,
            call=model,
        ).run(transport="stdio")


if __name__ == "__main__":
    main()
