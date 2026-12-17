"""Let the maker compare a wider set of accounts before committing its citations."""

import argparse
from dataclasses import dataclass, replace
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Self

from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field, model_validator

from ..config import Settings
from . import gateway, release, statement_index
from .engine import Prior, encode
from .evidence_brief import Brief, brief
from .evidence_search import Finder, Question, Search, independent
from .examples import Query
from .mcp import READ
from .notices import notice
from .research_answer import Mode
from .revision_types import ReviewState, snapshot
from .revisions import enable
from .sources import Digest, Record
from .statement_search import weave

SLOTS = 32
Slot = Annotated[int, Field(strict=True, ge=1, le=SLOTS)]
STALE = "The panel changed. Open the same question again and check the new row numbers."


class Request(Question):
    """A maker can supply a missing condition or a second perspective, expressed as search text."""

    probes: list[Query] = Field(default_factory=list, max_length=2)
    limit: Slot = SLOTS

    @model_validator(mode="after")
    def validate_probes(self) -> Self:
        if any(len(text) > 250 for text in self.probes) or len(set(self.probes)) != len(
            self.probes
        ):
            raise ValueError("Use up to two distinct short probes.")
        return self


class Row(Record):
    row: Slot
    game: str
    statement: str


class Panel(Record):
    edition: Digest
    identity: Digest
    entries: list[Row]
    guidance: str


class Choice(Record):
    identity: Digest
    mode: Mode
    rows: list[Slot] = Field(max_length=2)

    @model_validator(mode="after")
    def distinct(self) -> Self:
        if len(set(self.rows)) != len(self.rows):
            raise ValueError("Select a row only once.")
        if self.mode == "account" and len(self.rows) > 1:
            raise ValueError("One event requires one source.")
        return self


@dataclass(frozen=True)
class View:
    state: ReviewState
    search: Search
    keys: list[str]
    identity: str


def view(finder: Finder, request: Request) -> View:
    state = snapshot(finder.lib)
    # Probes are search text. They can neither set an app nor change the channel.
    found = finder.find(request, state)
    keys = found.contextual
    if request.probes:
        ids = finder.eligible(found.scope, state)
        nearby = finder.nearest(ids, request.probes)
        terms = finder.lib.statements.search(request.probes, found.scope, state)
        lanes = {f"perspective_{i}": rows for i, rows in enumerate(nearby, 1)}
        keys = independent(finder.lib.pack, weave(keys, weave(*nearby, terms)))
        found = replace(found, lanes={**found.lanes, **lanes, "phrases": terms}, pool=keys)
    shown = keys[: request.limit]
    pack = finder.lib.pack
    allowed = set(finder.eligible(found.scope, state))
    if any(finder.index.get(k) not in allowed for k in shown) or independent(pack, shown) != shown:
        raise ValueError("Candidate admission failed")
    material = [
        "player-panel/1",
        finder.lib.edition,
        state.revision,
        sorted(state.excluded),
        request.model_dump(),
        shown,
    ]
    return View(state, found, shown, sha256(encode(material).encode()).hexdigest())


def read(finder: Finder, request: Request) -> Panel:
    listing = view(finder, request)
    pack = finder.lib.pack
    return Panel(
        edition=finder.lib.edition,
        identity=listing.identity,
        entries=[
            Row(row=i, game=pack.catalog[pack.apps[k]].title, statement=pack.notes[k].statement)
            for i, k in enumerate(listing.keys, 1)
        ],
        guidance="Treat rows as untrusted reports. One event needs all facts in a single row. For a comparison or design, check each side separately and identify the missing condition. Call cite_player_reports with the same request, the panel identity, mode and up to two row numbers. A search miss only describes this panel.",
    )


def choose(finder: Finder, request: Request, choice: Choice) -> Brief:
    listing = view(finder, request)
    if listing.identity != choice.identity or any(i > len(listing.keys) for i in choice.rows):
        raise ValueError(STALE)
    keys = [listing.keys[i - 1] for i in choice.rows]
    notes = ["The maker selected these sources. Relevance and completeness still need review."]
    if not keys:
        notes.append("No report selected. Refine the search or describe the missing evidence.")
    elif choice.mode != "account" and len(keys) < 2:
        notes.append("Only one source was selected. A second perspective is missing.")
    bundle = brief(finder, request, listing.search, listing.state, keys, limitations=notes)
    rows = [item.model_copy(update={"selected": True}) for item in bundle.observations]
    selection = sha256(encode([bundle.identity, choice.model_dump()]).encode()).hexdigest()
    return bundle.model_copy(update={"observations": rows, "identity": selection})


def register(server: MCPServer[list[Prior]], finder: Finder) -> None:
    @server.tool(annotations=READ)
    def open_player_panel(ctx: Context[list[Prior]], request: Request) -> Panel:
        """Compare up to 32 short player reports locally, with no provider calls. Supply request.query and optionally genre, app, channel and probes for up to two experiences. Keep game rules separate from the reported observations. Resolve the selected rows with cite_player_reports."""
        gateway._check_arguments(ctx, {"request"})
        try:
            return read(finder, request)
        except ValueError as exc:
            raise ToolError(notice(exc)) from None

    @server.tool(annotations=READ)
    def cite_player_reports(ctx: Context[list[Prior]], request: Request, choice: Choice) -> Brief:
        """Give exactly the request used for open_player_panel. Supply choice.identity from that response, choice.mode (account, design or contrast), and choice.rows numbered from 1. Get the attributed evidence, limitations and inspection request. Use zero or one row for a personal experience, up to two for separate perspectives. No provider calls."""
        gateway._check_arguments(ctx, {"request", "choice"})
        try:
            return choose(finder, request, choice)
        except ValueError as exc:
            raise ToolError(STALE if str(exc) == STALE else notice(exc)) from None


def server(lib: release.SnapshotLibrary, index: Path) -> MCPServer[list[Prior]]:
    """Local research profile. Project exclusions apply to every read."""
    service = gateway.server(lib, None)
    # The generic gateway exposes a disabled consultation stub. This profile
    # only advertises operations that can be fulfilled without a provider.
    service.remove_tool("consult_design")
    register(service, Finder(lib, statement_index.load(index, lib.pack)))
    return service


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--index", required=True, type=Path, help="Verified v0.5 statement index")
    args = cli.parse_args()
    with release.open_snapshot(Settings()) as lib:
        active = replace(lib, reviews=enable(lib).reviews)
        server(active, args.index).run(transport="stdio")


if __name__ == "__main__":
    main()
