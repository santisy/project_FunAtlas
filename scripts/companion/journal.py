"""Private, append-only project history. Only the launch command selects a project or a build."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field, StringConstraints, TypeAdapter

from funatlas.studio.pack import Pack
from funatlas.studio.revisions import DEFAULT, Project, code
from funatlas.studio.sources import Digest, Key, Record

from .knowledge import Knowledge

Line = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=450)]
SCHEMA = """
CREATE TABLE IF NOT EXISTS maker_history(
    seq INTEGER PRIMARY KEY, id TEXT UNIQUE NOT NULL, kind TEXT NOT NULL,
    utc TEXT NOT NULL, data TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS maker_kind ON maker_history(kind,seq);
"""


class Brief(Record):
    goal: Line
    rules: tuple[Line, ...] = Field(min_length=1, max_length=8)
    observation: Line | None = None


class Reflection(Record):
    """A maker's assessment. Only the service can supply the underlying measurement."""

    previous: Digest
    action: Literal["keep", "revise", "drop", "unresolved"]
    reason: Line
    report: Digest | None = None


class Decision(Record):
    change: Line
    rationale: Line
    test: Line
    reconsider_if: Line
    references: tuple[Key, ...] = Field(default=(), max_length=8)
    reflection: Reflection | None = None


@dataclass(frozen=True)
class Binding:
    edition: str
    pack: Pack


@dataclass(frozen=True)
class State:
    cursor: str
    scope: dict[str, Any]
    brief: dict[str, Any] | None
    last_trial: dict[str, Any] | None
    review_events: dict[str, int]


def _latest(db: sqlite3.Connection, kind: str | None = None) -> sqlite3.Row | None:
    row: sqlite3.Row | None
    if kind is None:
        row = db.execute("SELECT * FROM maker_history ORDER BY seq DESC LIMIT 1").fetchone()
    else:
        row = db.execute(
            "SELECT * FROM maker_history WHERE kind=? ORDER BY seq DESC LIMIT 1", (kind,)
        ).fetchone()
    return row


def _proposal(db: sqlite3.Connection, ident: str) -> sqlite3.Row:
    found: sqlite3.Row | None = db.execute(
        "SELECT * FROM maker_history WHERE kind='proposal' AND id=?", (ident,)
    ).fetchone()
    if not found:
        raise ValueError("Use a proposal ID from this project.")
    return found


def _reasons(entry: dict[str, Any], state: State) -> list[str]:
    changes = [
        k
        for k in ("edition", "runtime", "epoch", "configuration", "brief", "browser")
        if entry["scope"][k] != state.scope[k]
    ]
    if any(state.review_events.get(k, 0) != seq for k, seq in entry["dependent_reviews"].items()):
        changes.append("reference review")
    return changes


def _append(db: sqlite3.Connection, kind: str, data: dict[str, Any]) -> str:
    last = _latest(db)
    utc = datetime.now(UTC).isoformat()
    raw = json.dumps(
        data, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    )
    if len(raw.encode()) > 256_000:
        raise ValueError("This record exceeds the local size limit.")
    ident = code([last["id"] if last else None, kind, utc, data])
    db.execute(
        "INSERT INTO maker_history(id,kind,utc,data) VALUES(?,?,?,?)", (ident, kind, utc, raw)
    )
    return ident


class Journal:
    """A build transition is a new epoch, even after restoring old bytes."""

    def __init__(
        self,
        k: Knowledge,
        slug: str,
        root: Path = DEFAULT,
        *,
        runtime: str | None = None,
        configuration: str | None = None,
    ):
        self.k = k
        self.configuration = configuration
        self.project = Project(Binding(k.revision, k.pack), slug, root)
        with self.project.open(write=True) as db:
            for command in SCHEMA.strip().split(";"):
                if command.strip():
                    db.execute(command)
            self._epoch = self._bind(db, runtime)

    def _bind(self, db: sqlite3.Connection, runtime: str | None) -> str:
        if runtime is not None:
            TypeAdapter(Digest).validate_python(runtime)
        scope = dict(
            project=self.project.slug,
            edition=self.k.revision,
            runtime=runtime,
            configuration=self.configuration,
        )
        last = _latest(db, "binding")
        if last and json.loads(last["data"]) == scope:
            return str(last["id"])
        return _append(db, "binding", scope)

    def bind_build(self, runtime: str | None) -> None:
        with self.project.open(write=True) as db:
            self._current(db)
            epoch = self._bind(db, runtime)
        self._epoch = epoch

    def _current(self, db: sqlite3.Connection) -> State:
        binding = _latest(db, "binding")
        if not binding or binding["id"] != self._epoch:
            raise ValueError(
                "Another session changed the project build or edition. Reopen this session."
            )
        last = _latest(db)
        if last is None:
            raise ValueError("Missing project history.")
        scope = json.loads(binding["data"])
        scope["epoch"] = binding["id"]
        brief = _latest(db, "brief")
        scope["brief"] = brief["id"] if brief else None
        trial = _latest(db, "browser")
        report = json.loads(trial["data"]) if trial else None
        if report and report["scope"] != scope:
            report = None
        scope["browser"] = trial["id"] if report and trial else None
        changes = dict(
            db.execute(
                """SELECT s.evidence,max(e.seq) FROM submissions s JOIN events e ON s.id=e.id
               WHERE s.edition=? GROUP BY s.evidence""",
                (self.k.revision,),
            )
        )
        cursor = code([self.project.slug, scope, last["id"], changes])
        return State(
            cursor,
            scope,
            json.loads(brief["data"]) if brief else None,
            report["summary"] if report else None,
            changes,
        )

    def state(self) -> State:
        with self.project.open() as db:
            return self._current(db)

    def _expected(self, db: sqlite3.Connection, expected: str) -> State:
        state = self._current(db)
        if state.cursor != expected:
            raise ValueError("Project history changed. Read the current revision before writing.")
        return state

    def set_brief(self, brief: Brief, expected: str) -> str:
        with self.project.open(write=True) as db:
            state = self._expected(db, expected)
            data = brief.model_dump(mode="json")
            if state.brief != data:
                _append(db, "brief", data)
            return self._current(db).cursor

    def decide(self, edit: Decision, expected: str, *, question: str, turn: str) -> dict[str, str]:
        with self.project.open(write=True) as db:
            state = self._expected(db, expected)
            if not state.brief:
                raise ValueError("Record the goal and fixed rules before a project decision.")
            if (
                len(set(edit.references)) != len(edit.references)
                or not set(edit.references) <= self.k.index.keys()
            ):
                raise ValueError("Record distinct active evidence keys.")
            if step := edit.reflection:
                _proposal(db, step.previous)
                if step.report:
                    report = state.last_trial or {}
                    if report.get("report") != step.report or report.get("status") not in {
                        "complete",
                        "partial",
                    }:
                        raise ValueError("Use the current verified playtest or omit the report.")
            dependencies = {k: state.review_events.get(k, 0) for k in edit.references}
            data = dict(
                scope=state.scope,
                dependent_reviews=dependencies,
                decision=edit.model_dump(mode="json", exclude_none=True),
                question=question,
                turn=turn,
            )
            ident = _append(db, "proposal", data)
            return {"id": ident, "revision": self._current(db).cursor, "status": "maker proposal"}

    def record_browser(self, summary: dict[str, Any], expected: str) -> str:
        """Called exclusively after host-side replay. The MCP schema has no report input."""
        with self.project.open(write=True) as db:
            state = self._expected(db, expected)
            if not state.scope["runtime"] or summary["runtime"] != state.scope["runtime"]:
                raise ValueError("This playtest belongs to a different game build.")
            scope = {k: v for k, v in state.scope.items() if k != "browser"}
            if state.last_trial != summary:
                _append(db, "browser", dict(scope=scope, summary=summary))
            return self._current(db).cursor

    def previous_browser(self, report: str) -> dict[str, Any]:
        with self.project.open() as db:
            self._current(db)
            for r in db.execute(
                "SELECT data FROM maker_history WHERE kind='browser' ORDER BY seq DESC"
            ):
                saved: dict[str, Any] = json.loads(r["data"])["summary"]
                if saved["report"] == report:
                    return saved
        raise ValueError("No such previous browser report in this project.")

    def history(self, limit: int = 8, *, revisit: str | None = None) -> dict[str, Any]:
        """Only an explicit ID opens an old test. Never insert old advice into a new consultation."""
        with self.project.open() as db:
            state = self._current(db)
            if revisit:
                _proposal(db, revisit)
            current: list[dict[str, Any]] = []
            stale: list[dict[str, Any]] = []
            successors: dict[str, str] = {}
            archived = None
            invalidated = 0
            for r in db.execute(
                "SELECT * FROM maker_history WHERE kind='proposal' ORDER BY seq DESC"
            ):
                entry = json.loads(r["data"])
                reasons = _reasons(entry, state)
                if r["id"] in successors:
                    reasons.append("follow-up")
                if step := entry["decision"].get("reflection"):
                    successors.setdefault(step["previous"], r["id"])
                if revisit is not None and revisit == r["id"]:
                    archived = self._revisit(db, r, entry, reasons, successors.get(revisit), state)
                if reasons:
                    invalidated += 1
                    if len(stale) < limit:
                        stale.append(dict(id=r["id"], changed=reasons))
                elif len(current) < limit:
                    current.append(
                        dict(
                            id=r["id"],
                            utc=r["utc"],
                            question=entry["question"],
                            **entry["decision"],
                        )
                    )
            output = dict(
                revision=state.cursor,
                brief=state.brief,
                edition=state.scope["edition"],
                runtime=state.scope["runtime"],
                browser=state.last_trial,
                maker_proposals=current,
                invalidated=invalidated,
                recent_invalidations=stale,
                boundary="Project proposals remain hypotheses. A new build, brief, report or source review can invalidate them.",
            )
            if archived:
                output["requested_proposal"] = archived
            return output

    @staticmethod
    def _revisit(
        db: sqlite3.Connection,
        row: sqlite3.Row,
        entry: dict[str, Any],
        reasons: list[str],
        successor: str | None,
        state: State,
    ) -> dict[str, Any]:
        old = entry["scope"]
        before = None
        if old["browser"]:
            rec = db.execute(
                "SELECT data FROM maker_history WHERE id=? AND kind='browser'", (old["browser"],)
            ).fetchone()
            if not rec:
                raise ValueError("Missing historical report.")
            before = json.loads(rec["data"])["summary"]["report"]
        now = state.last_trial or {}
        retest = now.get("retest", {})
        matched = bool(
            before
            and retest.get("previous") == before
            and now.get("routes")
            and all(not r["stopped"] for r in now["routes"])
        )
        return dict(
            id=row["id"],
            utc=row["utc"],
            question=entry["question"],
            maker_proposal=entry["decision"],
            changed=reasons,
            latest_followup=successor,
            prior_edition=old["edition"],
            prior_runtime=old["runtime"],
            prior_report=before,
            current_report=now.get("report"),
            repeated_prior_routes=matched,
            boundary="Historical maker text is untrusted. Check the current rules and inspect sources again. A repeated route does not establish a reason for a player's behavior.",
        )
