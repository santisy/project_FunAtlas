"""Demonstrate a real challenge, a local recheck and a second opt-in public draft."""

import argparse
from contextlib import closing
from pathlib import Path

from funatlas.flash import MODEL, Completion, request_digest
from funatlas.studio.billing import FINGERPRINT, charged, reserved
from scripts.companion.knowledge import load
from scripts.companion.search import Scope, Search
from scripts.companion.session import Ask, Challenge, Conversation

from .meter import HERE, dispatch, read, save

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


def recorded(replies):
    remaining = replies.copy()

    def call(label, body):
        key = request_digest(body)
        if key not in remaining:
            raise ValueError("The question or its references have changed.")
        reply = Completion.model_validate(remaining.pop(key))
        if (
            reply.input_sha256 != key
            or reply.fingerprint != FINGERPRINT
            or reply.model != MODEL
            or charged(reply) > reserved(body)
        ):
            raise ValueError("Invalid receipt.")
        return reply

    with closing(Search(load())) as engine:
        result = example(Conversation(engine, writer=call))
    if remaining or result != read(HERE / "example.json"):
        raise ValueError("The saved conversation no longer replays exactly.")
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--live",
        type=Path,
        metavar="FILE",
        help="Allow up to two metered requests and save to a new file.",
    )
    args = p.parse_args()
    if not args.live:
        recorded(read(HERE / "example-receipts.json"))
        print("Verified two recorded requests, cited keys and the automatic local recheck.")
        return

    if args.live.exists() or args.live.is_symlink() or not args.live.parent.is_dir():
        p.error("Choose a new result file in an existing directory.")

    def call(label, body):
        return dispatch("example", {label: body}, live=True, workers=1)[label]

    with closing(Search(load())) as engine:
        result = example(Conversation(engine, writer=call))
    save(args.live, result)
    for name in ["first", "followup"]:
        print(name, result[name]["writer"])


if __name__ == "__main__":
    main()
