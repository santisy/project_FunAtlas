"""Run every recorded question through the maker interface. No provider or database."""

from __future__ import annotations

import argparse

from ..common import check, digest, read, save
from ..lab.paths import Paths
from ..lab.session import SetBrief
from .history import FOUR
from .observe import ObservationSession, Question
from .study import BASE, FIELDS, SETTINGS, inputs

BRIEF = dict(
    project="sky-post",
    build="review",
    question="Can we preserve a delivery from this menu?",
    rules=[dict(name="delivery", text="Finish at or above 22 km.")],
)


def state(point):
    return dict(
        distance=dict(value=point.distance, unit="km"),
        fuel=dict(value=point.fuel, unit="fuel"),
        left=dict(value=point.left, unit="flights"),
        previous=point.path[-1] if point.path else "start",
    )


def tree(name, chart, revision):
    phase, slot, _ = name.split("-")
    locator = f"eval/v04/trials/{phase}/slot-{slot}/final/chart.json"
    return dict(
        revision=revision,
        origin="replay_reference",
        artifact=read(SETTINGS)["charts"][locator],
        goal=dict(field="distance", op="ge", value=dict(value=22, unit="km")),
        positions=[
            dict(path=list(pt.path), state=state(pt), actions=list(pt.cards))
            for pt in chart.values()
        ],
    )


def exercise(name, chart, reference, follow):
    session = ObservationSession(None)
    rev = session.set_brief(SetBrief(brief=BRIEF)).revision
    data = tree(name, chart, rev)
    report = session.remember(Paths.model_validate(data))
    check(report.root.gaps == 0, "Incomplete reference")
    seen = {}
    receipts = []
    paths = {pt.path: p for p, pt in chart.items()}

    def fetch(request):
        # Repeated calls can share a reply only when the entire request is identical.
        sig = digest(request.model_dump())
        if sig in seen:
            return seen[sig]
        result = session.ask(request)
        check(result.status in ("ask", "preserve", "closed", "unresolved"), "Unexpected status")
        check(not result.common_moves or result.status == "preserve", "Leaked suggestion")
        for entry in result.examples:
            p = paths[tuple(entry.path)]
            original = reference[p]
            check(entry.preserves == original["preserves"], "Example has invented moves")
            check(set(entry.visible) <= request.known.keys() | set(request.askable), "Exposure")
            for key, value in entry.visible.items():
                check(value == request.known.get(key, value), "Wrong witness value")
            if entry.continuation is None:
                check(not entry.preserves, "Expected success")
                continue
            prefix = tuple(entry.path)
            witness = tuple(entry.continuation)
            next_card = witness[len(prefix)]
            check(
                witness[: len(prefix)] == prefix and next_card in entry.preserves, "Illegal witness"
            )
            check(not result.common_moves or next_card in result.common_moves, "Wrong witness")
            end = chart[paths[witness]]
            check(not end.cards and end.distance >= 22, "Non-winning witness")
        seen[sig] = result
        return result

    for fields in (FIELDS, FOUR):
        steps = 0
        log = {}
        for p, point in chart.items():
            if not point.cards:
                continue
            known = {}
            askable = list(fields)
            asked = []
            while True:
                reply = fetch(
                    Question(
                        revision=rev,
                        tree=report.receipt,
                        menu=list(point.cards),
                        known=known,
                        askable=askable,
                    )
                )
                receipts.append(reply.receipt)
                if not reply.ask:
                    break
                check(reply.ask in askable and reply.status == "ask", "Invalid follow-up")
                steps += 1
                asked.append(reply.ask)
                askable.remove(reply.ask)
                known[reply.ask] = state(point)[reply.ask]
            verdict = reply.reason if reply.status == "unresolved" else reply.status
            log[p] = dict(ask=asked, outcome=verdict, moves=reply.common_moves)
            if fields == FIELDS:
                row = reference[p]
                check(
                    log[p] == dict(ask=row["ask"], outcome=row["outcome"], moves=row["shared"]),
                    "Different three-field trace",
                )
        if fields == FOUR:
            check(
                digest(log) == follow["log"] and steps == follow["total"], "Different history trace"
            )
    return dict(
        tree=report.receipt, calls=len(receipts), distinct=len(seen), sequence=digest(receipts)
    )


def run():
    before = read(BASE / "questions.json")["observations"]
    after = read(BASE / "history.json")["tables"]
    output = {}
    for name, chart in inputs().items():
        output[name] = exercise(name, chart, before[name], after[name]["adaptive"])
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args()
    target = BASE / "question-traces.json"
    result = run()
    if args.record:
        save(target, result)
    check(read(target) == result, "Changed traces")
    print("Ask and answer steps", sum(t["calls"] for t in result.values()))
    print("Unique requests", sum(t["distinct"] for t in result.values()))
