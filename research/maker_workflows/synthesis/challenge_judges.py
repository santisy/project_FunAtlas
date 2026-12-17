"""Issue masked, deduplicated comparisons with a separate review of cited evidence."""

from random import Random

from .challenge_plan import BASE
from .cohort import fingerprint, immutable, read, require
from .transfer_clients import read_table, write
from .transfer_mcp import exposures
from .transfer_plan import tasks
from .transfer_text import ADVICE, EVIDENCE

ORDER = "UCAD"
READERS = ("one", "two")
INSTRUCTIONS = (
    ADVICE.replace(
        "Do not compare alternatives.", "Assign the three grades before comparing alternatives."
    ).replace("behavior test reason.", "behavior test rank reason.")
    + """

Finally, for each question, rank the visible answers in terms of which you would actually implement and test first. Prefer meaningful differences in feasibility, the voluntary choice at stake, fit to the maker's observations and the ability to distinguish the intended benefit from a downside. Ignore writing style, specificity that adds no value and length. Do not reward novelty alone. Use dense ranks 1 for best, then 2 and so on. Equal merit should get the same rank, e.g. 1 1 2 2 or 1 1 1. No gaps. If presented with one answer, use rank 1. The reason should identify what matters to the practical decision."""
)
PANELS = dict(advice=INSTRUCTIONS, evidence=EVIDENCE)


def variants(q, study, source, replies):
    groups = {}
    for a in ORDER:
        current = replies[a][q]
        public = {k: current[k] for k in ("proposal", "test")}
        if study == "evidence":
            if not current["cite"]:
                continue
            public.update(
                link=current["link"],
                observations=[source[q][a]["records"][i - 1] for i in current["cite"]],
            )
        record = groups.setdefault(fingerprint(public), dict(shown=public, arms=[]))
        record["arms"].append(a)
    return list(groups.values())


def blind(replies):
    source = read(BASE / "source.json")
    questions = exposures(tasks(review=True))
    layout = {}
    for study, instructions in PANELS.items():
        for reader in READERS:
            rng = Random(fingerprint(["revision", study, reader, sorted(questions)]))
            order = sorted(questions)
            rng.shuffle(order)
            for j in (0, 1):
                folder = BASE / study / f"{reader}{j}"
                panel = []
                keys = {}
                for q in order[j::2]:
                    options = variants(q, study, source, replies)
                    rng.shuffle(options)
                    visible = {}
                    for record in options:
                        code = f"b{len(keys) + 1:03}"
                        visible[code] = record["shown"]
                        keys[code] = [q, record["arms"]]
                    if visible:
                        panel.append(
                            dict(
                                question=questions[q]["question"],
                                criterion=questions[q]["criterion"],
                                answers=visible,
                            )
                        )
                immutable(folder / "panel.json", panel)
                immutable(folder.parent / (folder.name + "-ids.json"), keys)
                write(folder / "rubric.txt", instructions)
                layout[folder] = (study, reader, keys)
    return layout


def readings(replies):
    result = {a: {q: {r: {} for r in READERS} for q in replies[a]} for a in ORDER}
    for folder, (study, reader, keys) in blind(replies).items():
        ranges = (
            dict(legal=1, behavior=1, test=1, rank=4)
            if study == "advice"
            else dict(contributions=2, flag=1)
        )
        rows = read_table(folder / "grades.tsv", ["id", *ranges, "reason"], keys)
        for row in rows:
            q, arms = keys[row["id"]]
            grades = {}
            for k, lim in ranges.items():
                require(
                    row[k] in {str(i) for i in range(int(k == "rank"), lim + 1)},
                    f"{folder.name} {row['id']} invalid {k}",
                )
                grades[k] = int(row[k])
            require(
                3 <= len(row["reason"].split()) <= 22, f"{folder.name} {row['id']} missing reason"
            )
            grades[study + "_reason"] = row["reason"]
            for arm in arms:
                target = result[arm][q][reader]
                require(not set(grades) & target.keys(), "Duplicate grade")
                target.update(grades)
    for q in replies["U"]:
        for r in READERS:
            ranks = set()
            for a in ORDER:
                g = result[a][q][r]
                if not replies[a][q]["cite"]:
                    require("flag" not in g, "Unexpected assessment")
                    g.update(flag=0, contributions=0, evidence_reason=None)
                require(
                    g.keys()
                    == {
                        "legal",
                        "behavior",
                        "test",
                        "rank",
                        "flag",
                        "contributions",
                        "advice_reason",
                        "evidence_reason",
                    },
                    "Incomplete assessment",
                )
                ranks.add(g["rank"])
            require(ranks == set(range(1, len(ranks) + 1)), f"Non-dense ranking {q} {r}")
    immutable(BASE / "ratings.json", result)
    return result
