"""Optional cross-source search on a reviewed local snapshot."""

from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError

from .case_catalog import Request
from .case_search import CaseSearch, Results
from .engine import Prior
from .gateway import _check_arguments
from .mcp import READ
from .notices import notice
from .sources import Digest, Key, Record


class Inspect(Record):
    edition: Digest
    keys: list[Key]


class Page(Results):
    inspect_evidence: Inspect | None


def register(server: MCPServer[list[Prior]], search: CaseSearch) -> None:
    """The ordinary tool has no operation predictions or causal labels."""
    if search.catalog.procedure:
        raise ValueError("This tool does not serve unverified operation labels")

    @server.tool(annotations=READ)
    def find_change_examples(ctx: Context[list[Prior]], request: Request) -> Page:
        """Find up to four candidate cases. Each pairs one developer announcement and one player statement from the same title. Supply query with the interaction. To restrict titles pass app, genre or a known record key explicitly. A title in query alone is only search text. With review_timing earlier or later only eligible review publication dates are compared. Check both statements and send inspect_evidence to inspect their provenance. The pair does not establish a shared operation, played version or a response to a patch."""
        _check_arguments(ctx, {"request"})
        try:
            page = search.search(request)
            keys = [k for pair in page.results for k in (pair.announcement.key, pair.player.key)]
            action = Inspect(edition=page.edition, keys=keys) if keys else None
            return Page(**page.model_dump(), inspect_evidence=action)
        except (ValueError, RuntimeError) as exc:
            if str(exc) == "The project changed during the search. Repeat the request.":
                raise ToolError("Project exclusions changed. Repeat this search.") from None
            raise ToolError(notice(exc)) from None
