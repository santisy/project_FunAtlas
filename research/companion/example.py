"""Demonstrate a real challenge, a local recheck and a second opt-in public draft."""

import argparse
from contextlib import closing

from scripts.companion.knowledge import load
from scripts.companion.search import Scope, Search
from scripts.companion.session import Ask, Challenge, Conversation

from .meter import HERE, dispatch, save

BRIEF = "My farm always replants a whole plot when it is empty. That rule must stay. Players can walk away until the goal completes. What decision could keep planning useful without bringing back repetitive clicks?"
FOLLOWUP = "A farm automatically replants a whole plot only when it is empty. This cannot change. All crops finish together and there is only one field. Players can wait for the goal. How could I add a planning decision without adding more fields or manual planting?"
SCOPE = Scope(app=2666510)


def example(instance):
    a = instance.consult(
        Ask(
            question=BRIEF,
            scope=SCOPE,
            search_terms="automatic sowing planning",
            send_to_flash=True,
        )
    )
    key = next(r["key"] for r in a["references"] if "macro planning" in r["statement"])
    objection = "This reference does not specify a single field or simultaneous crop completion."
    b = instance.challenge(
        Challenge(turn=a["turn"], key=key, observation=objection, category="scope")
    )["reconsider"]
    c = instance.consult(
        Ask(
            previous=b["turn"],
            question=FOLLOWUP,
            search_terms="automatic sowing empty field",
            send_to_flash=True,
        )
    )

    def slim(r):
        return {
            k: r[k] for k in ["question", "search_terms", "references", "connections", "writer"]
        }

    if b["writer"] is not None or any(
        key in {r["key"] for r in hit["references"]} for hit in (b, c)
    ):
        raise ValueError("A disputed example was reused.")
    return dict(
        edition=a["edition"],
        first=slim(a),
        challenge=dict(key=key, text=objection),
        local_recheck=slim(b),
        followup=slim(c),
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--live", action="store_true")
    args = p.parse_args()

    def call(label, body):
        return dispatch("example", {label: body}, live=args.live, workers=1)[label]

    with closing(Search(load())) as engine:
        result = example(Conversation(engine, writer=call))
    save(HERE / "example.json", result)
    for name in ["first", "followup"]:
        print(name, result[name]["writer"])


if __name__ == "__main__":
    main()
