"""Prepare a source-blind decomposition before fixed-budget public and archive trials."""

import re
from pathlib import Path

from .archive import PRIVATE, home
from .cohort import HERE, fingerprint, immutable, read, require
from .contrast_questions import BRIEF
from .seal import digest
from .transfer_clients import write
from .transfer_plan import hashes, tasks

BASE = PRIVATE / "paired"
PLANNER = BASE / "planner"
CODES = ("P", "Q", "R", "H")
PLAN = (
    BRIEF.replace("only the 18 English questions", "only the 12 English questions")
    .replace(
        "keys english and schinese. Each language",
        "keys english, schinese and probes. Each language",
    )
    .replace(
        "For topic choose",
        "probes is a list of exactly two different short English paraphrases, 6 to 23 words each, 20 to 180 characters each. Write as if summarizing what a player could report. Emphasize the interaction and the condition in each. Use distinct, natural, contrasting vocabulary. Do not discuss the search. No game titles.\n\nFor topic choose",
    )
    .replace(
        "two genuinely different player reactions or strategies in the question.",
        "two genuinely different player reactions or strategies in the question. For a personal report use two plausible wordings of a requested action and outcome or alternative reactions, without supplying new facts.",
    )
)


def requests(*, review=False):
    return {q: d for q, d in tasks(review=review).items() if d["kind"] in ("personal", "compare")}


def issue():
    home()
    cases = requests()
    require(len(cases) == 36, "Incorrect split")
    for j in range(3):
        path = PLANNER / f"group{j + 1}"
        immutable(
            path / "prompts.json",
            {q: {x: t[x] for x in ("genre", "question")} for q, t in list(cases.items())[j::3]},
        )
        write(path / "brief.txt", PLAN)


def validate(obj):
    require(
        isinstance(obj, dict) and set(obj) == {"english", "schinese", "probes"}, "Request fields"
    )
    p = obj["probes"]
    require(
        isinstance(p, list)
        and len(p) == 2
        and all(
            type(x) is str
            and x.isascii()
            and x.isprintable()
            and 6 <= len(x.split()) <= 23
            and 20 <= len(x) <= 180
            for x in p
        )
        and p[0] != p[1],
        "Probe fields",
    )
    for lang, pattern in (
        ("english", r"[a-zA-Z0-9 ]{2,39}"),
        ("schinese", r"[\u4e00-\u9fff]{2,12}"),
    ):
        facets = obj[lang]
        require(
            isinstance(facets, dict) and set(facets) == {"topic", "detail", "left", "right"},
            "Facets",
        )
        for phrases in facets.values():
            require(
                type(phrases) is list
                and 4 <= len(phrases) <= 9
                and all(
                    type(w) is str and w.strip() == w and re.fullmatch(pattern, w) for w in phrases
                )
                and len(set(phrases)) == len(phrases),
                "Lexicon",
            )


def plans():
    issue()
    result = {}
    for j in range(3):
        folder = PLANNER / f"group{j + 1}"
        items = read(folder / "terms.json")
        require(set(items) == set(read(folder / "prompts.json")), "Plan split")
        for q, v in items.items():
            try:
                validate(v)
            except ValueError as err:
                raise ValueError(f"{folder.name} {q} {err}") from None
        result.update(items)
    immutable(BASE / "plans.json", result)
    return result


def seal():
    inputs = [
        "contrast_search.py",
        "archive.py",
        "cohort.py",
        "desk_probe.py",
        "transport.py",
        "transfer_plan.py",
        "transfer_clients.py",
        "maker.py",
        "judging.py",
        "paired-plan.md",
    ]
    files = sorted(
        [HERE / n for n in inputs]
        + list(HERE.glob("paired*.py"))
        + [
            Path("src/funatlas/studio") / n
            for n in (
                "player_panel.py",
                "player_desk.py",
                "evidence_search.py",
                "statement_search.py",
                "names.py",
            )
        ]
    )
    signature = dict(
        files={str(p): digest(p) for p in files},
        prompts=hashes(),
        handling=fingerprint(PLAN),
        plans=fingerprint(plans()),
    )
    immutable(BASE / "seal.json", signature)
    print("Matched trial seal", fingerprint(signature))


if __name__ == "__main__":
    issue()
    print("Planner split", fingerprint(requests()), fingerprint(PLAN))
