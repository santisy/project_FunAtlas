"""Private, read-only diagnostic planning for a game maker."""

from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError

from .design_probes import Guidance, Request
from .engine import Prior
from .gateway import _check_arguments
from .mcp import READ
from .probe_choice import advise


def register(server: MCPServer[list[Prior]]) -> None:
    @server.tool(annotations=READ)
    def choose_design_probe(ctx: Context[list[Prior]], request: Request) -> Guidance:
        """Which observation could change the edit you choose? Provide plan with a goal, build ID, edits, possible scenarios with acceptable edit IDs, budget and tests in probes. Give each probe an instruction, positive integer cost and every possible outcome ID per scenario, including ambiguous outcomes. All names are short lowercase IDs. A common edit needs no further test. Otherwise minimize guaranteed worst-case cost. To continue, include the unchanged plan and identity and append actual results in observed. Never guess the result of a test. This tool plans, it does not run a game, call a provider or verify assumptions."""
        _check_arguments(ctx, {"request"})
        try:
            return advise(request)
        except (ValueError, RuntimeError):
            raise ToolError(
                "Check the scenario table, probe costs and recorded outcomes."
            ) from None
