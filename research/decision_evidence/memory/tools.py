"""Loaded only by the opt-in series profile."""

from __future__ import annotations

from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError

from ..lab.session import Session
from .series import Reply, Request, SeriesSession


def register(api, local, invoke):
    @api.tool(annotations=local)
    async def manage_playtest_series(ctx: Context[Session], request: Request) -> Reply:
        """Reuse actual completed runs on one fixed build, reset, goal and revision. For action observe, give run including an artifact SHA-256, plus start with priority and extra_runs only when starting a question. For each write after the first, previous must equal the outer head. A read may name an earlier question number. A withdraw with a concern code invalidates all earlier reports. Supply scope on every call. The caller plays the game and verifies all hashes."""

        def act(state: Session):
            if not isinstance(state, SeriesSession):
                raise ToolError("Use the series profile.")
            return state.follow(request)

        return invoke(ctx, "request", act)
