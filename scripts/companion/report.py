"""Turn checked browser observations into a short report for an AI game maker."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Any

from funatlas.studio.revisions import code

from .browser import BrowserFault, Grant, launch, protocol
from .routes import Goal, Run, explore
from .search import Query, Scope

if TYPE_CHECKING:
    from .session import Conversation


def feedback(result: dict[str, Any]) -> dict[str, Any]:
    """Only measured symptoms choose the next test. No diagnosis of a player's intentions."""
    kinds = result.get("issue_counts", {})
    if result["status"] == "withdrawn":
        return dict(
            interpretation="The input or repeatability check failed before a reliable conclusion.",
            alternative="The game may be asynchronous, randomized, unsupported or missing a required asset.",
            next_test="Fix the reported adapter or browser fault and repeat this seed in fresh contexts.",
        )
    if "meter_mismatch" in kinds:
        return dict(
            interpretation="The number a player reads can disagree with the declared resource balance.",
            alternative="The adapter may report the wrong balance or the display may still be animating.",
            next_test="Replay the first mismatch. Compare the displayed value, action cost and legal follow-up after the animation settles.",
            search="resource counter display update cost",
            topic="clarity",
        )
    if "incorrect_preview" in kinds:
        return dict(
            interpretation="A promised outcome disagrees with the state after the click.",
            alternative="The button may describe an eventual outcome instead of the next action.",
            next_test="Compare the forecast to the immediate outcome and clarify which step the preview describes.",
            search="preview next action outcome misleading",
            topic="clarity",
        )
    if kinds:
        return dict(
            interpretation="The visible controls and the declared choices need a closer look.",
            alternative="A modal, transition or mislabeled action could explain the discrepancy.",
            next_test="Replay the reported inputs. Compare each enabled button with the intended legal menu.",
            search="button click input controls",
            topic="controls",
        )
    resolved = result.get("goal") == "last_chance" and "move" in result["recovery"]
    if result["status"] == "partial" and not resolved:
        return dict(
            interpretation="Other choices may still change the outcome.",
            alternative="A seemingly poor opening could have an untested continuation.",
            next_test="Start with the next untried prefix or increase the operator's depth or start limit.",
        )
    if not result["won"]:
        return dict(
            interpretation="No declared route won under this reset.",
            alternative="The chosen seed may be exceptional or a control may be missing from the adapter.",
            next_test="Check the menu against the game rules, then try another seed before changing difficulty.",
            search="impossible puzzle valid solution",
            topic="puzzle",
        )
    if not result["lost"]:
        return dict(
            interpretation="Every tested sequence reached the win screen.",
            alternative="Players may be optimizing a score or learning a rule instead of avoiding defeat.",
            next_test="Compare the costs, timing and score of two winning routes against the intended goal.",
        )
    return dict(
        interpretation="A verified choice can close the last winning route before a loss is shown."
        if result["first_loss"]["move"] < len(result["first_loss"]["actions"])
        else "The first loss and a win differ at the last choice.",
        alternative="A committed choice may be intentional. The player may already understand the risk.",
        next_test="At the reported move, compare predictions with and without a consequence hint. Keep the rules fixed.",
        search="mistake undo hint solution restart",
        topic="recovery",
    )


def compare(previous: dict[str, Any], current: dict[str, Any]) -> dict[str, Any]:
    if previous["protocol"] != current["protocol"]:
        raise ValueError("Retest with the original seed, viewport, browser and exploration limits.")
    if "routes" not in previous or not previous["routes"] or current["status"] == "withdrawn":
        raise ValueError("Only repeatable routes can be compared.")
    changes = []
    for a, b in zip(previous["routes"], current["routes"], strict=True):
        if b["stopped"]:
            label = b["stopped"]
        elif a["actions"] != b["actions"]:
            raise ValueError("Retest inputs differ from the earlier report.")
        elif a["phase"] != b["phase"]:
            label = "outcome changed"
        elif a["trace"] != b["trace"]:
            label = "same outcome, different trace"
        else:
            label = "same observed trace"
        changes.append(
            dict(actions=a["actions"], before=a["phase"], after=b["phase"], comparison=label)
        )
    return dict(
        previous=previous["report"],
        build_changed=previous["runtime"] != current["runtime"],
        before_issues=previous["issue_counts"],
        after_issues=current["issue_counts"],
        routes=changes,
        limit="Replaying the same IDs can reach different labels. New paths in the revised build may still need testing.",
    )


def measure(
    grant: Grant,
    runtime: str,
    *,
    first: tuple[str, ...] = (),
    previous: dict[str, Any] | None = None,
    goal: Goal = "coverage",
) -> dict[str, Any]:
    repeat = None
    if previous:
        if first or goal != "coverage":
            raise ValueError("A retest uses the earlier actions.")
        if not previous.get("routes") or any(r["stopped"] for r in previous["routes"]):
            raise ValueError("Only repeatable routes can be compared.")
        repeat = [tuple(row["actions"]) for row in previous["routes"]]
    cfg = grant.settings
    with tempfile.TemporaryDirectory() as temp:
        dest = Path(temp) / "game"
        if grant.copy(dest) != runtime:
            raise ValueError("The granted build changed. Test the new build.")
        mode = protocol(cfg, "unavailable")
        try:
            with launch(dest, cfg) as browser:
                mode = protocol(cfg, browser.engine)
                if previous and previous["protocol"] != mode:
                    raise ValueError(
                        "Retest with the original seed, viewport, browser and exploration limits."
                    )
                result = explore(browser, cfg, first=first, repeat=repeat, goal=goal)
        except BrowserFault as exc:
            result = Run({}, [], fault=str(exc))
    if grant.identity() != runtime:
        raise ValueError("The granted build changed. Test the new build.")
    facts = dict(runtime=runtime, protocol=mode, **result.summary())
    if not result.fault:
        facts["routes"] = [r.public() for r in result.routes]
    record = dict(report=code(facts), **facts)
    if previous and not result.fault:
        record["retest"] = compare(previous, record)
    return record


def compact(report: dict[str, Any]) -> dict[str, Any]:
    fields = (
        "report",
        "runtime",
        "status",
        "error",
        "won",
        "lost",
        "open_branches",
        "issue_counts",
        "first_loss",
        "example_win",
        "next_untried",
        "goal",
        "recovery",
        "limit",
    )
    return {k: report[k] for k in fields if k in report}


class Playtester:
    def __init__(self, grant: Grant):
        self.grant = grant
        self.archive: dict[str, dict[str, Any]] = {}

    def refresh(self, s: Conversation) -> None:
        new = self.grant.current()
        if s.runtime != new:
            if s.journal:
                s.journal.bind_build(new)
            s.build_epoch += 1
            s.browser = None
            s.runtime = new

    def report(
        self,
        s: Conversation,
        *,
        first: tuple[str, ...] = (),
        compare_to: str | None = None,
        goal: Goal = "coverage",
    ) -> dict[str, Any]:
        self.refresh(s)
        if not s.runtime:
            raise ValueError("The operator's game needs an index.html.")
        old = None
        if compare_to:
            old = (
                s.project.previous_browser(compare_to)
                if s.journal
                else self.archive.get(compare_to)
            )
            if not old:
                raise ValueError("No such previous browser report in this project.")
        state = s.context()
        report = measure(self.grant, s.runtime, first=first, previous=old, goal=goal)
        if s.journal:
            if state.cursor is None:
                raise ValueError("Missing project history.")
            s.journal.record_browser(report, state.cursor)
        s.browser = report
        self.archive[report["report"]] = report
        if len(self.archive) > 8:
            self.archive.pop(next(iter(self.archive)))
        advice = feedback(report)
        references = []
        if "search" in advice:
            ask = Query(
                text=advice["search"], scope=Scope(topic=advice["topic"], role="player"), limit=2
            )
            hits = s.search.run(ask, blocked=state.blocked)
            references = s.search.render(hits)["references"]
        return dict(
            observed=report,
            interpretation=advice,
            possible_analogies=references,
            boundary="Only observed is a browser measurement. Examples from other games do not identify the cause of this result. No player was surveyed.",
        )
