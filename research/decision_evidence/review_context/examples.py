"""Six retrospective illustrations. The proposals are separate from both historical sources."""

from __future__ import annotations

from ..secondary import digest, require
from .verify import keep

# Include all four Wide passages on the named constraint. Two controls illustrate
# details already in the original excerpt, with or without the detail in the release.
PICKS = {
    25: (
        "wide",
        "FN",
        "What keeps a short menu profitable?",
        "The reviewer describes cycling through two or three profitable dishes despite the incentive to change the menu.",
        "The review gives no sales log. It cannot show which menu actually earned more.",
        "Replay the same orders and ingredient prices. Compare a small rotation with a broader menu, including preparation time and lost orders. Does variety ever pay for its cost?",
    ),
    34: (
        "first",
        "PL",
        "Where does the time go?",
        "The same excerpt also reports that finding small items on a small display took considerable effort on each level.",
        "Finding items is only part of the rule. This does not identify which item unlocks a particular puzzle.",
        "Keep item positions fixed. Compare the time to spot the item before any click with the number of missed clicks after spotting it. Adjust zoom and hit area separately.",
    ),
    67: (
        "first",
        "FE",
        "Did the defender have to stop every enemy?",
        "The summary already mentions weakened enemies reaching a defense that can finish off smaller ones. The earlier reading treated this as procedure.",
        "Whether this is a useful observation or a restatement of play is debatable. There is no second player or additional passage here.",
        "Pin one enemy and vary its remaining health at the final defense. Compare the last safe number of hits before defeat. Keep the threshold specific to the tested build.",
    ),
    14: (
        "wide",
        "FN",
        "Was it the board or the reward?",
        "The reviewer separately blames weak upgrades after a mission and unhelpful matches on the board for ending runs.",
        "The player names two possible constraints. This does not show how often either one made a loss unavoidable.",
        "Hold the mission and board fixed and vary only the upgrade offer. Then hold the offer fixed and change the board. Check which change restores a legal survival route.",
    ),
    59: (
        "wide",
        "FN",
        "When does recoil matter more than damage?",
        "The reviewer favors strong recoil when the ball gets stuck away from targets. They describe steering back toward enemies as valuable.",
        "The original passage discusses extra balls. This passage compares weapon choices. Both come from the same person’s account.",
        "Use the same starting positions for both weapons. Keep a corner start and a clear start separate. Measure time out of range as well as total hits.",
    ),
    107: (
        "wide",
        "FN",
        "What does asynchronous play unlock?",
        "The reviewer values participating in multiple matches without everyone being online together.",
        "A stated preference does not establish that people return, switch matches or finish them.",
        "Start two matches. Leave the first waiting on a remote turn, take a legal turn in the second, and resume the first. Check that no input or clock carries across.",
    ),
}


def bind(study, results, ranks):
    out = []
    focus_slots = set()
    for r in study["records"]:
        q = results["decisions"][r["rule"]]
        if q["group"] == "gap" and q["arms"]["wide"] == r["segment"] and keep(r, "F"):
            focus_slots.add(r["slot"])
    require(focus_slots == {k for k, v in PICKS.items() if v[0] == "wide"}, "Incomplete focus set")
    for n, (arm, expected, question, observation, limit, check) in PICKS.items():
        items = [r for r in study["records"] if r["slot"] == n]
        q = items[0]["rule"]
        profile = results["decisions"][q]
        current = profile["arms"][arm]
        row = next(x for x in items if x["segment"] == current)
        require(
            profile["group"] == "gap"
            and keep(row, "FP")
            and row["scope"] + row["detail"] == expected,
            "Unreviewed observation",
        )
        before = ranks["candidates"][row["original"]]
        after = ranks["candidates"][current]
        require(
            before["anchor"] == row["player"] and before["document"] == after["document"],
            "Lost review",
        )
        out.append(
            dict(
                **row,
                arm=arm,
                question=question,
                observation=observation,
                limit=limit,
                check=check,
                span=after["span"],
                document=after["document"],
                cited=before["span"],
            )
        )
    return out


def validate(load):
    cards = load("review-examples")
    ranks = load("review-ranks")
    rows = bind(load("review-scope"), load("review-results"), ranks)
    require(len(rows) == len(cards), "Wrong illustration count")
    for r, card in zip(rows, cards, strict=True):
        a, b = card["rule"], card["player"]
        require(
            card["reading"] == r
            and a["channel"] == "wiki"
            and b["channel"] == "review"
            and a["role"] == "rule"
            and b["role"] == "player"
            and a["source"]["key"] == r["rule"]
            and b["source"]["key"] == r["player"]
            and b["original_span"] == r["cited"]
            and b["document"] == r["document"]
            and a["dataset"] == b["dataset"] == ranks["inputs"]["edition"]
            and a["app"] == b["app"] == ranks["candidates"][r["segment"]]["app"]
            and a["game"] == b["game"]
            and a["attribution"]
            and a["link"]
            == "https://en.wikipedia.org/w/index.php?oldid="
            + r["rule"].split("-w")[-1].split("-")[0]
            and not b["link"]
            and card["receipt"] == digest([a, b, r]),
            "Mismatched illustration",
        )
    return len(cards)


def export():
    from contextlib import closing

    from ..common import save
    from ..lab.library import Inspect, Released
    from ..replay import DATA, load

    items = bind(load("review-scope"), load("review-results"), load("review-ranks"))
    with closing(Released()) as book:

        def open_source(key):
            return book.open(Inspect(key=key), book.allowed).model_dump(mode="json")

        output = []
        for r in items:
            a = open_source(r["rule"])
            b = open_source(r["player"])
            output.append(dict(rule=a, player=b, reading=r, receipt=digest([a, b, r])))
    save(DATA / "review-examples.json", output)
    print("Illustrations", validate(load))


if __name__ == "__main__":
    export()
