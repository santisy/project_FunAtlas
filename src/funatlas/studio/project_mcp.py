"""Private stdio conversation state. All source text is resolved from the active edition."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from threading import Lock

from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from . import gateway
from .discovery import cite
from .engine import Prior
from .evidence_search import Finder
from .mcp import READ
from .notices import notice
from .project_notes import ArchivedReport, Handoff, Project, Reference, Update
from .project_state import ChangeError, Page
from .revision_types import snapshot
from .revisions import Project as ReviewProject

WRITE = ToolAnnotations(
    read_only_hint=False, destructive_hint=True, idempotent_hint=False, open_world_hint=False
)


class Notes:
    def __init__(self) -> None:
        self._pages: dict[tuple[str, str], Page] = {}
        self._guard = Lock()

    def open(self, finder: Finder, scope: Project, change: Update | None = None) -> Handoff:
        with self._guard:
            lib = finder.lib
            if isinstance(lib.reviews, ReviewProject) and scope.project != lib.reviews.slug:
                raise ChangeError("Use the operator's configured project for this session.")
            state = snapshot(lib)
            excluded = set(state.excluded)
            key = scope.project, scope.build
            page = self._pages.get(key, Page(scope, lib.edition, {}))
            if page.edition != lib.edition:
                raise ChangeError("Use a new session after a release change.")

            def resolve(r: Reference) -> ArchivedReport | None:
                if r.edition != lib.edition or r.key not in finder.index or r.key in excluded:
                    return None
                return ArchivedReport(
                    **r.model_dump(),
                    account=cite(lib.pack, r.key),
                    # The curator exposes a project-wide revision. Reconfirm pinned
                    # accounts even after an exclusion is subsequently lifted.
                    review_revision=state.revision,
                    local_comments=state.shared(r.key),
                )

            if change is not None:
                if key not in self._pages and len(self._pages) >= 8:
                    raise ChangeError("Use up to eight project and build combinations per session.")
                page, result = page.apply(change, resolve)
            else:
                result = page.view(resolve)
            if snapshot(lib) != state:
                raise ChangeError("A source review changed. Read the current project again.")
            if change is not None:
                self._pages[key] = page
            return result

    def clear(self) -> None:
        with self._guard:
            self._pages.clear()


class Session(list[Prior]):
    def __init__(self) -> None:
        super().__init__()
        self.notes = Notes()


@asynccontextmanager
async def conversation(_: MCPServer[list[Prior]]) -> AsyncIterator[list[Prior]]:
    session = Session()
    try:
        yield session
    finally:
        session.notes.clear()
        session.clear()


def _run(
    ctx: Context[list[Prior]], finder: Finder, scope: Project, change: Update | None = None
) -> Handoff:
    session = ctx.request_context.lifespan_context
    if not isinstance(session, Session):
        raise ToolError("Use one private design session.")
    try:
        return session.notes.open(finder, scope, change)
    except ChangeError as exc:
        raise ToolError(str(exc)) from None
    except (RuntimeError, ValueError) as exc:
        raise ToolError(notice(exc)) from None


def register(service: MCPServer[list[Prior]], finder: Finder) -> None:
    @service.tool(annotations=READ)
    def read_design_notes(ctx: Context[list[Prior]], scope: Project) -> Handoff:
        """Read the current maker rules, unverified feedback, player account references, proposals and unresolved objections for this project and build in this session. Return head for the next revise_design_notes call. Never treat a proposal as a rule or a blocked proposal as current."""
        gateway._check_arguments(ctx, {"scope"})
        return _run(ctx, finder, scope)

    @service.tool(annotations=WRITE)
    def revise_design_notes(ctx: Context[list[Prior]], change: Update) -> Handoff:
        """Record local updates for this session only. Use scope with project and build slugs, previous from the last head or null on first write, and ordered actions. Each name has one kind. Use rule for explicit maker rules, feedback for reports with origin, reference for player key and edition, proposal for an edit, prediction, risk, test and required input names. The default protects all current rules. Use rules named only when all relevant rules are explicitly listed in requires. A challenge or withdraw on a name suspends downstream suggestions. Review and replace them by name in dependency order. No automatic persistence or changes to public data."""
        gateway._check_arguments(ctx, {"change"})
        return _run(ctx, finder, change.scope, change)
