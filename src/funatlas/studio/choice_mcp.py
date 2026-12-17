"""Register a strictly local tool without taking filenames, scripts or game URLs."""

from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError

from . import gateway
from .choice_audit import Audit, inspect
from .choice_tree import ChoiceStudy
from .engine import Prior
from .mcp import READ


def register(service: MCPServer[list[Prior]]) -> None:
    @service.tool(annotations=READ)
    def inspect_choice_space(ctx: Context[list[Prior]], study: ChoiceStudy) -> Audit:
        """Check whether choices can still win and what a player could decide without seeing the seed. Supply deterministic scenarios. Each has a name and nodes starting at index 0. A decision has seen (public information only) and moves (every visible action code to a unique later index). A leaf has outcome win, loss or unknown. Include follow with scenario and moves for a replay. No code execution, provider or preference claim."""
        gateway._check_arguments(ctx, {"study"})
        try:
            return inspect(study)
        except ValueError:
            raise ToolError("Check the scenarios, observations and legal moves.") from None
