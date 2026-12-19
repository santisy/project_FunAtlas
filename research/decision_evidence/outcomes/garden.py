"""Test a maker's declared reversal condition after the worker has waited for an empty plot."""

from __future__ import annotations

from ..lab.linked_acceptance import BRIEF, amount

PLANS = {"equal": (4, 2), "slower": (4, 3), "extra": (6, 3), "unknown": None}
HARVEST = dict(field="harvest", unit="baskets", prefer="larger")
DAYS = dict(field="elapsed", unit="days", prefer="smaller")
LENSES = {
    "both": [HARVEST, DAYS],
    "order": [dict(HARVEST, target=amount(4, "baskets")), DAYS],
    "yield": [HARVEST],
    "time": [DAYS],
}
TOOL = "compare_plan_outcomes"


def brief(name):
    return dict(
        BRIEF,
        build=f"empty-{name}",
        question="After the worker waits for an empty plot, what do the two plans change?",
        rules=[
            *BRIEF["rules"],
            dict(name="order", text="Deliver at least four baskets from the new sowing."),
        ],
    )


def garden(version, scenario):
    """One controlled choice. The elapsed time includes sowing and growing."""
    positions = [
        dict(path=[], actions=["radish", "squash"], state={"standing": amount(0, "crops")})
    ]
    for plan, example in (("radish", (4, 2)), ("squash", PLANS[scenario])):
        if example:
            baskets, days = example
            positions.append(
                dict(
                    path=[plan],
                    actions=[],
                    state=dict(harvest=amount(baskets, "baskets"), elapsed=amount(days, "days")),
                )
            )
    return dict(
        revision=version,
        origin="hypothetical",
        goal=dict(field="harvest", op="ge", value=amount(4, "baskets")),
        positions=positions,
    )


def question(version, receipt, lens):
    return dict(
        revision=version,
        tree=receipt,
        focus=[],
        control="player",
        include="goal",
        objectives=LENSES[lens],
    )
