"""Explore legal button histories. Two fresh contexts must agree on every recorded position."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal, Protocol

from funatlas.studio.revisions import code
from research.decision_evidence.probes.explore import compare as difference

from .browser import BrowserFault, Frame, Options

Path = tuple[str, ...]
Tree = dict[Path, Frame]
Goal = Literal["coverage", "last_chance"]
BROKEN_MENU = {
    "missing_or_duplicate_button",
    "unexpected_button",
    "covered_button",
    "no_legal_action",
}


class Player(Protocol):
    def move(self, action: str | None) -> Frame: ...


@dataclass(frozen=True)
class Route:
    requested: Path
    path: Path
    outcome: str
    frames: tuple[Frame, ...]
    interruption: str | None = None

    def public(self) -> dict[str, Any]:
        return dict(
            actions=list(self.path),
            phase=self.outcome,
            stopped=self.interruption,
            trace=code([f.model_dump(mode="json") for f in self.frames]),
        )


def walk(driver: Player, target: Path, depth: int, *, extend: bool, prefer: Path = ()) -> Route:
    frames = [driver.move(None)]
    path: Path = ()
    while len(path) < depth:
        frame = frames[-1]
        if len(path) == len(target) and not extend:
            break
        if frame.ended or not frame.moves:
            break
        i = len(path)
        if i < len(target):
            action = target[i]
        elif i < len(prefer) and prefer[i] in frame.ids:
            action = prefer[i]
        else:
            action = frame.moves[0].id
        if action not in frame.ids:
            break
        path = (*path, action)
        try:
            frames.append(driver.move(action))
        except BrowserFault as exc:
            exc.attempted = path
            raise
    stop = None
    if len(path) < len(target):
        stop = "earlier ending" if frames[-1].ended else "unavailable action"
    return Route(target, path, frames[-1].phase, tuple(frames), stop)


def observe(tree: Tree, route: Route, replay: Route) -> None:
    """Reject a divergent replay or any disagreement with previously checked prefixes."""
    if route.path != replay.path or route.frames != replay.frames:
        raise BrowserFault("divergent_replay")
    for i, frame in enumerate(route.frames):
        prefix = route.path[:i]
        if prefix in tree and frame != tree[prefix]:
            raise BrowserFault("conflicting_prefix")
        if (frame.ended and frame.moves) or len(set(frame.ids)) != len(frame.ids):
            raise BrowserFault("invalid_state")
    tree.update({route.path[:i]: frame for i, frame in enumerate(route.frames)})


def frontier(tree: Tree, depth: int) -> list[Path]:
    """Try each earlier alternative before digging further into one family of choices."""
    return [
        (*path, a)
        for path, frame in sorted(tree.items(), key=lambda p: len(p[0]))
        if not frame.ended and len(path) < depth
        for a in frame.ids
        if (*path, a) not in tree
    ]


@dataclass(frozen=True)
class Reach:
    wins: int
    losses: int
    gaps: int
    witness: Path | None

    @property
    def status(self) -> str:
        return (
            "win observed"
            if self.wins
            else "incomplete"
            if self.gaps
            else "no win under this prefix"
        )


def reachability(tree: Tree) -> dict[Path, Reach]:
    """Each untried input, broken menu or missing terminal contributes an unresolved branch."""
    result = {}
    for path, frame in sorted(tree.items(), key=lambda r: -len(r[0])):
        if frame.ended:
            won = frame.phase == "won"
            result[path] = Reach(int(won), int(not won), 0, path if won else None)
            continue
        children = [result.get((*path, a), Reach(0, 0, 1, None)) for a in frame.ids]
        menu_issue = not children or any(item.kind in BROKEN_MENU for item in frame.issues)
        winner = min((r.witness for r in children if r.witness is not None), key=len, default=None)
        result[path] = Reach(
            sum(r.wins for r in children),
            sum(r.losses for r in children),
            sum(r.gaps for r in children) + int(menu_issue),
            winner,
        )
    return result


def explain_loss(tree: Tree, reach: dict[Path, Reach], path: Path) -> dict[str, Any]:
    """The latest valid rescue requires a verified win and a complete failed continuation."""
    if tree[path].phase != "lost":
        raise ValueError("Choose a terminal loss.")
    if not reach[()].wins:
        return {
            "status": "unresolved" if reach[()].gaps else "no winning route from this start",
            "actions": list(path),
        }
    for i in range(1, len(path) + 1):
        failed = reach[path[:i]]
        if failed.wins:
            continue
        if failed.gaps:
            return {"status": "unresolved", "actions": list(path)}
        parent = path[: i - 1]
        alternatives = [
            a for a in tree[parent].ids if (*parent, a) in reach and reach[(*parent, a)].wins
        ]
        if not alternatives:
            raise ValueError("No winning alternative was verified.")
        example = reach[(*parent, alternatives[0])].witness
        if (
            example is None
            or example[:i] != (*parent, alternatives[0])
            or example not in tree
            or tree[example].phase != "won"
        ):
            raise ValueError("A winning alternative requires a verified witness.")
        same_suffix = [
            a
            for a in alternatives
            if (end := tree.get((*parent, a, *path[i:]))) and end.phase == "won"
        ]
        return {
            "status": "last recoverable choice on this route",
            "actions": list(path),
            "move": i,
            "before": list(parent),
            "chosen": path[i - 1],
            "closed_endings": failed.losses,
            "observed_alternatives": alternatives,
            "winning_example": list(example),
            "same_remaining_ids": same_suffix,
            "limit": "A different choice can change later button meanings. Replay the whole winning example.",
        }
    raise ValueError("A loss cannot retain a winning continuation.")


def issues(tree: Tree) -> list[dict[str, Any]]:
    findings = []
    for path, frame in tree.items():
        for item in frame.issues:
            findings.append(dict(after=list(path), **item.model_dump()))
        if path:
            prev = tree[path[:-1]]
            act = next(v for v in prev.moves if v.id == path[-1])
            if act.predict and act.predict != frame.phase:
                findings.append(
                    dict(
                        after=list(path),
                        kind="incorrect_preview",
                        item=act.id,
                        expected=act.predict,
                        observed=frame.phase,
                    )
                )
    return findings


@dataclass
class Run:
    tree: Tree
    routes: list[Route]
    attempts: int = 0
    fault: str | None = None
    failure_target: Path = ()
    depth: int = 24
    focus: Path = ()

    def next_target(self) -> Path | None:
        options = frontier(self.tree, self.depth)
        if not options:
            return None
        if not self.focus:
            return options[0]
        # Other unexplored subtrees can still matter to general coverage.
        # Stop only after the failed continuation and a legal rescue have been verified.
        if "move" in explain_loss(self.tree, reachability(self.tree), self.focus):
            return None
        return min(options, key=lambda p: difference(self.focus, p).rank("latest"))

    def recovery(self, loss: dict[str, Any]) -> dict[str, Any]:
        if "move" not in loss:
            return {"status": loss["status"]}

        def labels(path: list[str]) -> list[str]:
            return [
                next(m.label for m in self.tree[tuple(path[:i])].moves if m.id == key)
                for i, key in enumerate(path)
            ]

        return dict(
            losing_buttons=labels(loss["actions"]),
            winning_buttons=labels(loss["winning_example"]),
            move=loss["move"],
            limit="These labels were visible along the two tested paths. Changing one choice can change which actions become available.",
        )

    def summary(self) -> dict[str, Any]:
        if self.fault:
            return {
                "status": "withdrawn",
                "error": self.fault,
                "reproduce": list(self.failure_target),
                "verified_before_failure": len(self.routes),
                "limit": "A browser check failed. Do not reuse a conclusion from these paths.",
            }
        reach = reachability(self.tree)
        start = reach[()]
        reports = issues(self.tree)
        losses = [path for path, f in self.tree.items() if f.phase == "lost"]
        root = self.tree[()]
        first_loss = explain_loss(self.tree, reach, losses[0]) if losses else None
        pending = self.next_target()
        deeper = frontier(self.tree, 24) if not pending and self.depth < 24 else []
        result = {
            "status": "complete" if not start.gaps else "partial",
            "positions": len(self.tree),
            "verified_routes": len(self.routes),
            "browser_starts": self.attempts,
            "won": start.wins,
            "lost": start.losses,
            "open_branches": start.gaps,
            "example_win": list(start.witness) if start.witness is not None else None,
            "first_loss": first_loss,
            "opening": [
                dict(
                    id=m.id,
                    label=m.label,
                    result=reach[(m.id,)].status if (m.id,) in reach else "untried",
                )
                for m in root.moves
            ],
            "issue_counts": dict(Counter(row["kind"] for row in reports)),
            "examples": reports[:4],
            "next_untried": list(pending) if pending else None,
            "trace": code([(path, f.model_dump(mode="json")) for path, f in self.tree.items()]),
            "limit": "These are button sequences from a fixed seed under the declared action menu. Counts are not player win rates. They cannot measure fun or undisclosed actions.",
        }
        if deeper and len(deeper[0]) > self.depth:
            result["next_untried"] = list(deeper[0])
            result["minimum_next_depth"] = len(deeper[0])
        if self.focus and first_loss:
            result["goal"] = "last_chance"
            result["recovery"] = self.recovery(first_loss)
        return result


def explore(
    driver: Player,
    cfg: Options,
    *,
    first: Path = (),
    repeat: Sequence[Path] | None = None,
    goal: Goal = "coverage",
) -> Run:
    """Broaden coverage, diagnose a given loss, or repeat just the earlier inputs."""
    if goal not in ("coverage", "last_chance") or (
        goal == "last_chance" and (not first or repeat is not None)
    ):
        raise ValueError("For last_chance, supply one complete losing sequence without compare_to.")
    if len(first) > cfg.depth or (
        repeat is not None
        and (
            not repeat
            or first
            or len(repeat) > cfg.starts
            or any(len(p) > cfg.depth for p in repeat)
        )
    ):
        raise ValueError("The requested sequence exceeds this test budget.")
    run = Run({}, [], depth=cfg.depth)
    targets = [first] if repeat is None else list(repeat)
    while targets and len(run.routes) < cfg.starts:
        target = targets.pop(0)
        attempted = target
        try:
            run.attempts += 1
            route = walk(
                driver,
                target,
                cfg.depth,
                extend=repeat is None and (goal == "coverage" or bool(run.routes)),
                prefer=run.focus,
            )
            if route.interruption and repeat is None:
                raise ValueError("Start with a legal sequence of action IDs.")
            run.attempts += 1
            attempted = route.path
            replay = walk(driver, route.path, cfg.depth, extend=False)
            observe(run.tree, route, replay)
            if goal == "last_chance" and not run.routes:
                if route.outcome != "lost":
                    raise ValueError(
                        "For last_chance, supply one complete losing sequence without compare_to."
                    )
                run.focus = route.path
            run.routes.append(route)
        except BrowserFault as exc:
            run.fault = str(exc)
            run.failure_target = exc.attempted if exc.attempted is not None else attempted
            break
        if repeat is None:
            next_target = run.next_target()
            targets = [next_target] if next_target else []
    return run
