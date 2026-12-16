"""Private requests for missing evidence, independent of cited feedback and retrieval."""

import sqlite3
from datetime import UTC, datetime
from secrets import token_hex
from typing import Annotated, Any, Literal
from unicodedata import normalize

from mcp.server import MCPServer
from mcp.server.context import CallNext, HandlerResult, ServerRequestContext
from mcp.types import CallToolResult, TextContent
from pydantic import Field, ValidationError, field_validator

from .genres import Genre
from .mcp import QUEUE, READ, checked_input
from .revisions import Project, code
from .service import Library
from .sources import Record

Identifier = Annotated[str, Field(pattern=r"^q[0-9a-f]{32}$")]
Question = Annotated[str, Field(strict=True, min_length=8, max_length=500)]
Decision = Literal["approve", "reject", "revoke"]
Status = Literal["pending", "approved", "rejected", "revoked"]
TRANSITIONS: dict[tuple[Status, Decision], Status] = {
    ("pending", "approve"): "approved",
    ("pending", "reject"): "rejected",
    ("approved", "revoke"): "revoked",
}
SCHEMA = (
    """CREATE TABLE IF NOT EXISTS evidence_requests (
        id TEXT PRIMARY KEY, edition TEXT NOT NULL, genre TEXT NOT NULL, question TEXT NOT NULL,
        digest TEXT NOT NULL, UNIQUE(edition,genre,question)
    )""",
    """CREATE TABLE IF NOT EXISTS evidence_request_events (
        seq INTEGER PRIMARY KEY, id TEXT NOT NULL REFERENCES evidence_requests(id),
        step INTEGER NOT NULL, status TEXT NOT NULL, utc TEXT NOT NULL, UNIQUE(id,step)
    )""",
    """CREATE VIEW IF NOT EXISTS evidence_request_latest AS
        SELECT q.*,e.seq,e.step,e.status,e.utc FROM evidence_requests q
        JOIN evidence_request_events e USING(id)
        WHERE e.step=(SELECT max(step) FROM evidence_request_events WHERE id=q.id)""",
)


class Inquiry(Record):
    genre: Genre
    question: Question

    @field_validator("question")
    @classmethod
    def plain(cls, value: str) -> str:
        text = normalize("NFC", " ".join(value.split()))
        if not 8 <= len(text) <= 500 or any(
            not c.isprintable() and c not in "\t\r\n" for c in value
        ):
            raise ValueError("Supply a short plain-text question")
        return text


class Lookup(Record):
    id: Identifier


class Receipt(Lookup):
    status: Status
    step: int = Field(strict=True, ge=1)


class Item(Receipt, Inquiry):
    """Only a local operator can inspect the question and its review history."""

    utc: str


class EvidenceRequests:
    def __init__(self, project: Project) -> None:
        self.project = project
        with project.open(write=True) as db:
            for statement in SCHEMA:
                db.execute(statement)

    def _current(self, db: sqlite3.Connection, identifier: str) -> Receipt:
        row = db.execute(
            "SELECT id,status,step FROM evidence_request_latest WHERE id=? AND edition=?",
            (identifier, self.project.edition),
        ).fetchone()
        if not row:
            raise ValueError("Unknown request for this project and edition")
        return Receipt.model_validate(dict(row))

    def status(self, identifier: str) -> Receipt:
        with self.project.open() as db:
            return self._current(db, identifier)

    def _digest(self, identifier: str, inquiry: Inquiry) -> str:
        # Bind the permission to the original question without deriving a public ID from it.
        return code(
            [self.project.slug, self.project.edition, identifier, inquiry.genre, inquiry.question]
        )

    def submit(self, inquiry: Inquiry) -> Receipt:
        edition = self.project.edition
        with self.project.open(write=True) as db:
            row = db.execute(
                "SELECT id FROM evidence_requests WHERE edition=? AND genre=? AND question=?",
                (edition, inquiry.genre, inquiry.question),
            ).fetchone()
            if row:
                return self._current(db, row["id"])
            pending = db.execute(
                "SELECT count(*) FROM evidence_request_latest WHERE edition=? AND status='pending'",
                (edition,),
            ).fetchone()[0]
            if pending >= 200:
                raise ValueError("Review pending requests before adding further questions")
            identifier = "q" + token_hex(16)
            db.execute(
                "INSERT INTO evidence_requests(id,edition,genre,question,digest) VALUES(?,?,?,?,?)",
                (
                    identifier,
                    edition,
                    inquiry.genre,
                    inquiry.question,
                    self._digest(identifier, inquiry),
                ),
            )
            db.execute(
                "INSERT INTO evidence_request_events(id,step,status,utc) VALUES(?,1,'pending',?)",
                (identifier, datetime.now(UTC).isoformat()),
            )
            return self._current(db, identifier)

    def entries(self, *, history: bool = False) -> list[Item]:
        table = (
            "evidence_requests JOIN evidence_request_events USING(id)"
            if history
            else "evidence_request_latest"
        )
        with self.project.open() as db:
            rows = db.execute(
                f"SELECT id,status,step,genre,question,utc FROM {table} WHERE edition=? ORDER BY seq",
                (self.project.edition,),
            )
            return [Item.model_validate(dict(row)) for row in rows]

    def decide(self, identifier: str, step: int, action: Decision) -> Receipt:
        """Only the operator can grant or withdraw permission for offline research."""
        with self.project.open(write=True) as db:
            current = self._current(db, identifier)
            status = TRANSITIONS.get((current.status, action))
            if type(step) is not int or step != current.step or not status:
                raise ValueError("Stale or invalid request decision")
            db.execute(
                "INSERT INTO evidence_request_events(id,step,status,utc) VALUES(?,?,?,?)",
                (identifier, step + 1, status, datetime.now(UTC).isoformat()),
            )
            return self._current(db, identifier)

    def approved(self, identifier: str) -> Inquiry:
        """Recheck permission and the stored fields before each use."""
        with self.project.open() as db:
            row = db.execute(
                """SELECT genre,question,digest FROM evidence_request_latest
                   WHERE id=? AND edition=? AND status='approved'""",
                (identifier, self.project.edition),
            ).fetchone()
            if not row:
                raise ValueError("Request is not approved for research in this project and edition")
            inquiry = Inquiry(genre=row["genre"], question=row["question"])
            if row["digest"] != self._digest(identifier, inquiry):
                raise ValueError("The approved request has changed")
            return inquiry


async def _private_inputs(ctx: ServerRequestContext[Any], call_next: CallNext) -> HandlerResult:
    # SDK argument errors can echo the entire question, even for a missing genre.
    params = ctx.params or {}
    if ctx.method == "tools/call":
        try:
            if params.get("name") == "request_evidence":
                Inquiry.model_validate(params.get("arguments"))
            elif params.get("name") == "evidence_request_status":
                Lookup.model_validate(params.get("arguments"))
        except ValidationError:
            return CallToolResult(
                is_error=True,
                content=[TextContent(type="text", text="Check the evidence request arguments.")],
            )
    return await call_next(ctx)


def register(server: MCPServer[Any], lib: Library) -> None:
    project = lib.reviews
    if (
        not lib.evidence_preview
        or not isinstance(project, Project)
        or project.edition != lib.edition
    ):
        return
    requests = EvidenceRequests(project)
    server.middleware.append(_private_inputs)

    @server.tool(annotations=QUEUE)
    @checked_input
    def request_evidence(genre: Genre, question: Question) -> Receipt:
        """Only at the user's request, queue one missing-evidence question for local review. Omit personal details and secrets. Repeating it is safe. No search, model call or evidence change occurs."""
        return requests.submit(Inquiry(genre=genre, question=question))

    @server.tool(annotations=READ)
    @checked_input
    def evidence_request_status(id: Identifier) -> Receipt:
        """Check an evidence request in this project and edition. Returns only receipt metadata."""
        return requests.status(id)
