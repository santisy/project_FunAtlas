"""Compare default coverage and loss diagnosis on the same known games and starts."""

from __future__ import annotations

import argparse
from collections import Counter
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from funatlas.studio.revisions import code
from research.decision_evidence.timing.oracle import Turn
from research.decision_evidence.timing.study import NAMES, table
from scripts.companion.browser import Frame, Grant, Move, Options
from scripts.companion.report import measure
from scripts.companion.routes import explain_loss, explore, reachability

from .maker.evidence import CHOICES, SLOTS, build, load
from .meter import HERE, digest, read, save
from .protocol import require

BUDGETS = (2, 6, 17)
GOALS = ("coverage", "last_chance")
SAVED = HERE / "recovery.json"
BROWSER = HERE / "recovery-browser.json"


class Driver:
    """Reveal one visited menu or final score per call. Search receives no outcome table."""

    def __init__(self, states):
        self.path = ()
        self.frames = {}
        for path, point in states.items():
            self.frames[path] = Frame(
                phase="play" if point.actions else "won" if point.won else "lost",
                stage=1,
                turn=len(path),
                state=code([path, point.score]),
                view=code(list(point.actions)),
                moves=tuple(Move(id=x, label=x, predict="") for x in point.actions),
            )

    def move(self, action):
        self.path = () if action is None else (*self.path, action)
        return self.frames[self.path]


def honey(entry):
    rows = {
        prefix: Turn(0, CHOICES, None) for n in range(3) for prefix in product(CHOICES, repeat=n)
    }
    for route in entry["browser"]["routes"]:
        rows[tuple(route["actions"])] = Turn(0, (), route["phase"] == "won")
    return rows


def verify_loss(loss, tree, truth, observed):
    correct = truth[loss]
    require(tuple(observed["actions"]) == loss, "Wrong loss cited.")
    if "move" not in observed:
        require(observed["status"] == "unresolved", "False closure.")
        return 0
    i = observed["move"]
    win = tuple(observed["winning_example"])
    complete = correct["closed"]
    seen = {p for p, r in tree.items() if r.phase == "lost" and p[:i] == loss[:i]}
    require(
        i == correct["latest"]
        and win in correct["winners"]
        and tree[win].phase == "won"
        and win[: i - 1] == loss[: i - 1]
        and win[i - 1] != loss[i - 1]
        and complete == seen
        and observed["closed_endings"] == len(complete),
        "Unsupported recovery claim.",
    )
    return 1


def oracle(states):
    wins = {p for p, r in states.items() if r.won}
    losses = {p for p, r in states.items() if r.won is False}
    require(wins and losses, "Expected a game with both endings.")
    answers = {}
    for loss in losses:
        latest = 1 + max(i for i in range(len(loss)) if any(p[:i] == loss[:i] for p in wins))
        answers[loss] = dict(
            winners=wins, latest=latest, closed={p for p in losses if p[:latest] == loss[:latest]}
        )
    return answers


def evaluate(states):
    truth = oracle(states)
    driver = Driver(states)
    output = {}
    for budget in BUDGETS:
        cfg = Options(starts=budget, depth=max(map(len, states)))
        results = {}
        for goal in GOALS:
            counts = Counter()
            events = []
            for loss in sorted(truth):
                run = explore(driver, cfg, first=loss, goal=goal)
                require(
                    not run.fault
                    and len(run.routes) <= budget
                    and run.attempts == 2 * len(run.routes),
                    "Unverified route.",
                )
                reach = reachability(run.tree)
                answer = explain_loss(run.tree, reach, loss)
                certified = verify_loss(loss, run.tree, truth, answer)
                openings = len({r.path[0] for r in run.routes})
                counts.update(
                    proven=certified,
                    any_win=int(reach[()].wins > 0),
                    routes=len(run.routes),
                    starts=run.attempts,
                    first_buttons=openings,
                    all_openings=int(openings == len(states[()].actions)),
                )
                events.append([loss, [r.path for r in run.routes], answer.get("move")])
            results[goal] = dict(
                **counts, unresolved=len(truth) - counts["proven"], trace=digest(events)
            )
        output[str(budget)] = results
    return dict(
        losses=len(truth),
        outcomes=digest([(p, x.won) for p, x in sorted(states.items()) if x.won is not None]),
        tests=output,
    )


def run():
    packet = load()
    games = {}
    for name in (*NAMES, *SLOTS):
        if name in NAMES:
            states, _ = table(name)
        else:
            states = honey(packet["slots"][name]["phases"]["final"])
        games[name] = evaluate(states)
        print("Checked", name, games[name]["losses"], flush=True)
    stats = {}
    for n in BUDGETS:
        stats[str(n)] = {}
        for goal in GOALS:
            total = Counter()
            for row in games.values():
                total.update({k: x for k, x in row["tests"][str(n)][goal].items() if k != "trace"})
            stats[str(n)][goal] = dict(total)
    return dict(losses=sum(g["losses"] for g in games.values()), budgets=stats, games=games)


def browser():
    packet = load()
    rows = []
    for name in SLOTS:
        entry = packet["slots"][name]["phases"]["final"]
        states = honey(entry)
        driver = Driver(states)
        loss = next(path for path in product(CHOICES, repeat=3) if not states[path].won)
        with TemporaryDirectory() as temp:
            dest = Path(temp) / "game"
            build(dest, entry)
            settings = Options(starts=6, depth=3)
            g = Grant(dest, settings=settings)
            for goal in GOALS:
                run = explore(driver, settings, first=loss, goal=goal)
                measured = measure(g, g.identity(), first=loss, goal=goal)
                require(
                    measured.get("routes")
                    and not measured["issue_counts"]
                    and [(r.path, r.outcome) for r in run.routes]
                    == [(tuple(r["actions"]), r["phase"]) for r in measured["routes"]]
                    and measured["first_loss"] == run.summary()["first_loss"],
                    "Browser and recorded tree differ.",
                )
                rows.append(dict(slot=name, goal=goal, report=measured))
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--browser", action="store_true")
    p.add_argument("--record", action="store_true")
    args = p.parse_args()
    data, target = (browser(), BROWSER) if args.browser else (run(), SAVED)
    if args.record:
        save(target, data)
    require(data == read(target), "Replay changed.")
    if args.browser:
        for row in data:
            print(row["slot"], row["goal"], row["report"]["first_loss"])
    else:
        print(data["losses"], data["budgets"])


if __name__ == "__main__":
    main()
