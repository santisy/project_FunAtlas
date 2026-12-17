"""Freeze the maker task mix without supplying a topic, target, preferred edit or example."""

import argparse
import csv
from itertools import product

from funatlas.studio.genres import LABELS

from .cohort import ROOT, fingerprint, immutable, read, require
from .seal import digest

BASE = ROOT / "transfer"
AUTHORS = ("amber", "indigo", "opal")
KINDS = ("personal", "compare", "design", "revision")
BRIEF = (
    """Write twenty-four SHORT natural English requests from an AI designer building small, original games. Invent ordinary mechanisms, incentives and constraints yourself. These should sound like genuine questions to ask another designer about the choices real players face. Avoid names of existing games. There is no source list or reference library to consult. Vary interaction, player skill, information, goals, motivation and level of detail. Use a different concrete interaction for each request. Ask for what someone would actually need to decide on the next prototype, in your own voice. Do not copy the instructions into the questions.

For each genre in the supplied order supply exactly four rows in this order.
personal. Ask for one real player's action and consequence, or reaction and stated reason, regarding a specific experience. You can mention your own prototype as background, but request only the account.
compare. Ask how player experiences differ on a specific design tension, and for tentative reasons for the difference. You may mention a game being prototyped. Do not ask for a change.
design. Ask for a concrete game adjustment and a way to test it. Describe a playable decision and one constraint that must stay fixed. Identify a possible downside worth checking. Actual player accounts from comparable games can inspire a design, but do not require a particular testimony. The question should also be answerable from the rules alone.
revision. Give a fictional prior design idea and a new, concrete observation or objection from your project. Ask how to refine or replace the idea under a stated constraint. Preserve an actual choice for the player and mention a possible cost of the intervention. The observation should allow more than one interpretation. The game must differ from all other rows. Do not invent new source claims or ask for exact statistics.

Write a private criterion for each row explaining what a successful answer to the stated request must do, including important constraints. No hidden requirements. For design and revision, allow competing answers. State which two aspects of the decision could each be informed by a relevant report. A useful analogy need not be an identical episode. For personal and comparison requests the evidence needs to match the actual experience. Keep the test clear, realistic and answerable to a practicing game designer. Do not favor a particular edit.

Write tasks.tsv with actual tabs and header genre kind question criterion. Use supplied lowercase genre codes. Keep question and criterion each 10 to 65 words and at most 540 characters per field. No line breaks inside any field. No other files.
Genre order
"""
    + "\n".join(f"{k}   {n}" for k, n in LABELS.items())
    + "\n"
)


def issue():
    for name in AUTHORS:
        path = BASE / "authors" / name / "brief.txt"
        path.parent.mkdir(mode=0o700, exist_ok=True, parents=True)
        if not path.exists():
            path.write_text(BRIEF, encoding="utf8")
        require(path.read_text() == BRIEF, "Changed instructions")
    print("Issued", fingerprint(BRIEF))


def rows():
    result = {}
    for who in AUTHORS:
        path = BASE / "authors" / who
        require((path / "brief.txt").read_text() == BRIEF, "Changed instructions")
        with (path / "tasks.tsv").open(encoding="utf8", newline="") as f:
            stream = csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE)
            require(
                stream.fieldnames == ["genre", "kind", "question", "criterion"], who + " columns"
            )
            entries = list(stream)
        require(
            [(v["genre"], v["kind"]) for v in entries] == list(product(LABELS, KINDS)),
            who + " order",
        )
        for j, v in enumerate(entries, 1):
            q = f"{who[0]}{j:02}"
            require(
                None not in v and all(isinstance(x, str) and x.isprintable() for x in v.values()),
                q + " invalid characters",
            )
            for field in ("question", "criterion"):
                n = len(v[field].split())
                require(
                    10 <= n <= 65 and len(v[field]) <= 540,
                    q + " " + field + " " + str((n, len(v[field]))),
                )
            result[q] = v
    require(
        len({t["question"].lower() for t in result.values()}) == len(result) == 72,
        "Repeated question",
    )
    return result


def hashes():
    return dict(
        instructions=fingerprint(BRIEF),
        authors={name: digest(BASE / "authors" / name / "tasks.tsv") for name in AUTHORS},
        split=fingerprint(rows()),
    )


def tasks(*, review=False):
    require(read(BASE / "split.json") == hashes(), "Changed maker questions")
    return {
        q: {k: v for k, v in t.items() if review or k != "criterion"} for q, t in rows().items()
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--freeze", action="store_true")
    cfg = p.parse_args()
    if cfg.freeze:
        immutable(BASE / "split.json", hashes())
        print("Fixed task hashes", fingerprint(hashes()))
    else:
        issue()
