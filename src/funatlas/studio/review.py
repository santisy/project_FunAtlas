"""Optional review queue. Only a separate operator can change an objection's status."""

import json
from hashlib import sha256
from typing import Literal

from pydantic import Field

from ..db import Conn
from .reader import Concern
from .service import Library
from .sources import Digest, Key, Record

State = Literal["pending", "accepted", "dismissed", "withdrawn"]
Decision = Literal["accepted", "dismissed", "withdrawn"]


def fingerprint(value: dict[str, str]) -> str:
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


class Scope(Record):
    """Opaque local slugs only. Do not put names, secrets or personal identifiers here."""

    project: Key
    build: Key
    cohort: Key

    @property
    def digest(self) -> str:
        return fingerprint(self.model_dump())


class Objection(Record):
    edition: Digest
    study: Key
    note: Key
    concern: Concern
    scope: Scope

    def identity(self) -> dict[str, str]:
        return {**self.model_dump(exclude={"scope"}), "context_hash": self.scope.digest}


class Ticket(Record):
    id: Digest
    edition: Digest
    study: Key
    note: Key
    concern: Concern
    step: int = Field(ge=1, strict=True)
    status: State


class Ruling(Record):
    id: Digest
    expected_step: int = Field(ge=1, strict=True)
    status: Decision


def current(conn: Conn, key: str) -> Ticket:
    row = conn.execute(
        """SELECT id,edition,study,note,concern,step,status FROM atlas_ticket
           JOIN atlas_review USING(id) WHERE id=%s ORDER BY step DESC LIMIT 1""",
        (key,),
    ).fetchone()
    if row is None:
        raise ValueError("Unknown ticket")
    return Ticket.model_validate(row)


def file(lib: Library, request: Objection) -> Ticket:
    study = lib.pack.studies.get(request.study)
    if (
        request.edition != lib.edition
        or not study
        or request.note not in study.support + study.counter
    ):
        raise ValueError("Use a cited note from the indicated study in the pinned edition")
    fields = request.identity()
    key = fingerprint(fields)
    with lib.pool.connection() as conn, conn.transaction():
        created = conn.execute(
            """INSERT INTO atlas_ticket(id,edition,study,note,concern,context_hash)
            VALUES (%(id)s,%(edition)s,%(study)s,%(note)s,%(concern)s,%(context_hash)s)
            ON CONFLICT (id) DO NOTHING RETURNING id""",
            {**fields, "id": key},
        ).fetchone()
        if created:
            conn.execute("INSERT INTO atlas_review(id,step,status) VALUES (%s,1,'pending')", (key,))
        return current(conn, key)


def decide(conn: Conn, ruling: Ruling) -> Ticket:
    """Serialize transitions and reject stale operator decisions. Never rewrite the preceding row."""
    with conn.transaction():
        conn.execute("SELECT id FROM atlas_ticket WHERE id=%s FOR UPDATE", (ruling.id,))
        ticket = current(conn, ruling.id)
        legal = {"pending": {"accepted", "dismissed"}, "accepted": {"withdrawn"}}
        if ruling.expected_step != ticket.step or ruling.status not in legal.get(
            ticket.status, set()
        ):
            raise ValueError("Stale or invalid transition. Review the latest ticket first.")
        conn.execute(
            "INSERT INTO atlas_review(id,step,status) VALUES (%s,%s,%s)",
            (ticket.id, ticket.step + 1, ruling.status),
        )
        return current(conn, ticket.id)


def tickets(
    lib: Library,
    *,
    scope: Scope | None = None,
    study: str | None = None,
    status: State = "pending",
    limit: int = 20,
) -> list[Ticket]:
    if not 1 <= limit <= 100:
        raise ValueError("Choose a limit between 1 and 100")
    with lib.read() as conn:
        rows = conn.execute(
            """SELECT t.id,t.edition,t.study,t.note,t.concern,r.step,r.status FROM atlas_ticket t
            CROSS JOIN LATERAL (SELECT step,status FROM atlas_review
                  WHERE id=t.id ORDER BY step DESC LIMIT 1) r
            WHERE t.edition=%(edition)s AND r.status=%(status)s
              AND (%(context)s::text IS NULL OR t.context_hash=%(context)s)
              AND (%(study)s::text IS NULL OR t.study=%(study)s)
            ORDER BY t.created,t.id LIMIT %(limit)s""",
            dict(
                edition=lib.edition,
                context=scope.digest if scope else None,
                study=study,
                status=status,
                limit=limit,
            ),
        ).fetchall()
    return [Ticket.model_validate(row) for row in rows]
