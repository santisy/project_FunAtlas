"""Compare reachable outcomes without assigning arbitrary weights to the maker's objectives."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Literal, Self

from pydantic import Field, model_validator

from funatlas.studio.sources import Digest, Key, Record

from ..common import check, digest
from ..lab.checks import Amount, Condition, State, check_value
from ..lab.paths import Actions, Path, PathReport, Paths, Prefix, Signal, order
from ..questions.observe import ObservationSession

Vector = tuple[int, ...]
Status = Literal[
    "incomplete",
    "unconfirmed_control",
    "terminal",
    "single_action",
    "no_eligible",
    "one_eligible",
    "same_outcomes",
    "same_frontier",
    "partial_cover",
    "split",
]


class Objective(Signal):
    """Beyond target, improvement counts as a tie. For smaller, this is a floor."""

    target: Amount | None = None

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if self.target and self.target.unit != self.unit:
            raise ValueError("Use the objective unit for its target")
        return self

    def score(self, raw: int) -> int:
        better = 1 if self.prefer == "larger" else -1
        value = better * raw
        return min(value, better * self.target.value) if self.target else value


class Comparison(Record):
    revision: Digest
    tree: Digest
    focus: Path
    control: Literal["player", "chance_or_opponent", "unknown"]
    include: Literal["goal", "all"]
    objectives: list[Objective] = Field(min_length=1, max_length=2)

    @model_validator(mode="after")
    def separate(self) -> Self:
        if len({x.field for x in self.objectives}) != len(self.objectives):
            raise ValueError("Use distinct objectives")
        return self


class Route(Record):
    path: Path
    reached_goal: bool
    actual: dict[Key, Amount]
    counted: dict[Key, Amount]
    available_after: Actions


class Option(Record):
    action: Key
    reached: int
    missed: int
    success_path: Path | None
    failure_path: Path | None
    eligible: int
    distinct: int
    efficient: int
    lost_if_removed: int
    # For a necessary action the example always shows an exclusive vector.
    example: Route | None
    unavailable: Route | None


class Consequences(Record):
    request: Comparison
    receipt: Digest
    origin: str
    artifact: Digest | None
    goal: Condition
    status: Status
    distinct: int | None
    efficient: int | None
    cover_all: Actions
    exclusive: Actions
    options: list[Option]
    next_check: Path | None
    missing: str | None
    guidance: str = (
        "Only the declared endings and objectives count. All remaining steps must be controlled "
        "by the player in one fixed scenario. A route proves possibility, not likelihood. "
        "Efficient means no measured outcome improves one objective without sacrificing another. "
        "The comparison of attainable sets excludes moves with no eligible ending. Inspect both "
        "goal counts too. Target values cap improvements. Losses refer to removing one move at "
        "a time. Equal measured outcomes can hide different risks, paths and player experiences. "
        "Do not infer fun, equal gameplay, or a recommendation to remove a move."
    )


def efficient(vectors: set[Vector]) -> set[Vector]:
    """Maximize each signed coordinate. Sweep the second in decreasing first-coordinate order."""
    result = set()
    high = None
    for row in sorted(vectors, reverse=True):
        if len(row) == 1:
            return {row}
        if high is None or row[1] > high:
            high = row[1]
            result.add(row)
    return result


def classify(branches, live, covering):
    if not branches:
        return "terminal"
    if len(branches) == 1:
        return "single_action"
    if not live:
        return "no_eligible"
    if len(live) == 1:
        return "one_eligible"
    if all(keys == live[0] for keys in live[1:]):
        return "same_outcomes"
    if len(covering) == len(live):
        return "same_frontier"
    return "partial_cover" if covering else "split"


@dataclass(frozen=True)
class Snapshot:
    report: PathReport
    menus: dict[Prefix, tuple[str, ...]]
    endings: dict[Prefix, tuple[bool, State]]

    @classmethod
    def capture(cls, report: PathReport, tree: Paths):
        menus = {}
        endings = {}
        for pos in sorted(tree.positions, key=lambda r: order(r.path)):
            path = tuple(pos.path)
            menus[path] = tuple(sorted(pos.actions or []))
            if pos.actions == [] and not report.root.gaps:
                met, _ = check_value(tree.goal, pos.state, {})
                check(met is not None, "Incomplete terminal goal")
                endings[path] = met, pos.model_copy(deep=True).state
        return cls(report.model_copy(deep=True), menus, endings)

    def compare(self, query: Comparison) -> Consequences:
        anchor = self.report
        check(
            anchor.receipt == query.tree and anchor.revision == query.revision,
            "Unknown playtest receipt for this revision",
        )
        focus = tuple(query.focus)
        check(focus in self.menus, "Focus must be an observed position")

        def reply(status, **kwargs):
            data = dict(
                request=query.model_dump(),
                origin=anchor.origin,
                artifact=anchor.artifact,
                goal=anchor.goal.model_dump(),
                status=status,
                distinct=None,
                efficient=None,
                cover_all=[],
                exclusive=[],
                options=[],
                next_check=None,
                missing=None,
            )
            data.update(kwargs)
            return Consequences(**data, receipt=digest(["consequences-v1", data]))

        if query.control != "player":
            return reply("unconfirmed_control")
        if anchor.root.gaps:
            return reply(
                "incomplete", next_check=anchor.root.next_check, missing=anchor.root.missing
            )
        actions = self.menus[focus]
        if not actions:
            return reply("terminal")
        n = len(focus)
        objectives = query.objectives
        branches: dict[str, set[Vector]] = {a: set() for a in actions}
        owners: dict[Vector, dict[str, Prefix]] = defaultdict(dict)
        counts = {a: [0, 0] for a in actions}
        first: dict[tuple[str, bool], Path] = {}
        for path, (won, fields) in self.endings.items():
            if path[:n] != focus:
                continue
            action = path[n]
            counts[action][int(won)] += 1
            first.setdefault((action, won), list(path))
            if not won and query.include == "goal":
                continue
            outcome = []
            for metric in objectives:
                value = fields.get(metric.field)
                if not isinstance(value, Amount) or value.unit != metric.unit:
                    reason = (
                        "missing"
                        if value is None
                        else "type mismatch for"
                        if not isinstance(value, Amount)
                        else "unit mismatch for"
                    )
                    return reply(
                        "incomplete", next_check=list(path), missing=f"{reason} {metric.field}"
                    )
                outcome.append(metric.score(value.value))
            key = tuple(outcome)
            owners[key].setdefault(action, path)
            branches[action].add(key)
        front = efficient(set(owners))

        def witness(available, action=None):
            if not available:
                return None
            # One reproducible proof. This ordering is not a recommendation.
            key = max(available)
            names = sorted(owners[key])
            path = owners[key][action if action is not None else names[0]]
            won, values = self.endings[path]
            return dict(
                path=list(path),
                reached_goal=won,
                actual={m.field: values[m.field].model_dump() for m in objectives},
                counted={
                    m.field: dict(value=v if m.prefer == "larger" else -v, unit=m.unit)
                    for m, v in zip(objectives, key, strict=True)
                },
                available_after=names,
            )

        live = [s for s in branches.values() if s]
        covering = []
        exclusive = []
        options = []
        for action, vectors in branches.items():
            offered = front & vectors
            lost = {v for v in offered if len(owners[v]) == 1}
            if offered and offered == front:
                covering.append(action)
            if lost:
                exclusive.append(action)
            missed, reached = counts[action]
            options.append(
                dict(
                    action=action,
                    reached=reached,
                    missed=missed,
                    success_path=first.get((action, True)),
                    failure_path=first.get((action, False)),
                    eligible=reached + (missed if query.include == "all" else 0),
                    distinct=len(vectors),
                    efficient=len(offered),
                    lost_if_removed=len(lost),
                    example=witness(lost or offered or vectors, action),
                    unavailable=witness(front - offered),
                )
            )
        return reply(
            classify(actions, live, covering),
            distinct=len(owners),
            efficient=len(front),
            cover_all=covering,
            exclusive=exclusive,
            options=options,
        )


class OutcomeSession(ObservationSession):
    """Keep terminal measurements only with the optional comparison profile."""

    def __init__(self, book):
        super().__init__(book)
        self.samples: dict[str, Snapshot] = {}

    def set_brief(self, request):
        progress = super().set_brief(request)
        self.samples.clear()
        return progress

    def remember(self, tree: Paths) -> PathReport:
        report = super().remember(tree)
        self.samples = {k: s for k, s in self.samples.items() if k in self.trees}
        self.samples[report.receipt] = Snapshot.capture(report, tree)
        return report

    def compare(self, query: Comparison) -> Consequences:
        check(self.version == query.revision, "Read the latest brief revision")
        check(query.tree in self.samples, "Unknown playtest receipt for this revision")
        return self.samples[query.tree].compare(query)
