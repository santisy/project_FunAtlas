"""Read-only service harness. Engines differ at the finder constructor only."""

import sys
from pathlib import Path

from mcp.server import MCPServer

from funatlas.config import Settings
from funatlas.studio import investigation_mcp, project_mcp, release, statement_index
from funatlas.studio.compact_search import CompactFinder, ScopedFinder
from funatlas.studio.evidence_search import Finder
from funatlas.studio.mcp import register_local_tools


def main():
    finders = {"reference": Finder, "statements": CompactFinder, "context": ScopedFinder}
    with release.open_snapshot(Settings()) as lib:
        index = statement_index.load(Path(sys.argv[2]), lib.pack)
        finder = finders[sys.argv[1]](lib, index)
        app = MCPServer("FunAtlas", log_level="WARNING", lifespan=project_mcp.conversation)
        register_local_tools(app, lib, current=True)
        investigation_mcp.register(app, finder)
        app.run(transport="stdio")


if __name__ == "__main__":
    main()
