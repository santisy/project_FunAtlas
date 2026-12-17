"""Build anonymous candidate pools after all the corresponding study arms are closed."""

from research.maker_workflows.architecture.common import BASE, check, read
from research.maker_workflows.architecture.requests import HOME
from research.maker_workflows.interaction import reading_trial as reading
from research.maker_workflows.interaction.reading_analysis import safety
from research.maker_workflows.relations.supplement import AREA

from .screen import OUT, cases

ARMS = ("H", "A", "B", "C", "D", "repeat", "C24", "C96", "M24", "M96", "P96")


def stage(pool, shown, cited, complete):
    check(len(cited) == len(set(cited)) <= 2 and len(shown) <= 8, "Not an assessed panel")
    check(set(cited) <= set(shown) <= set(pool), "Non-nested evidence")
    return dict(pool=pool, shown=shown, cited=cited, complete=complete)


def tables():
    check((AREA / "results.json").is_file(), "Complete supplementary assessments first")
    work = cases()
    panels = read(BASE / "analysis/windows.json")
    answers = read(HOME / "answers.json")
    results = read(BASE / "analysis/metrics.json")
    survey = read(OUT / "nominations.json")
    check(set(work) == set(survey), "Incomplete survey")
    rows = {q: {} for q in work}
    for q in work:
        for a in "HABCD":
            window = panels[q][a]
            rows[q][a] = stage(
                window["considered"],
                window["shown"],
                list(answers[q][a]["refs"].values()),
                results[q][a]["complete"],
            )
    ranks = reading.slates()
    ranks["P96"] = read(AREA / "protected.json")
    for directory, routes in ((reading.RUN, reading.ARMS), (AREA, ("P96",))):
        finals = read(directory / "answers.json")
        chosen = read(directory / "selected.json")
        grades = [read(directory / (side + "-ratings.json")) for side in ("left", "right")]
        for q, t in work.items():
            for a in routes:
                answer = finals[q][a]
                vote = safety(t, answer, [r[q][a] for r in grades])
                pool = rows[q]["A"]["pool"] if a == "A" else ranks[a][q]
                name = "repeat" if a == "A" else a
                rows[q][name] = stage(
                    pool, chosen[q][a]["keys"], list(answer["refs"].values()), vote["complete"]
                )
    candidates = {}
    for q, arms in rows.items():
        check(set(arms) == set(ARMS), "Arm missing")
        check(arms["repeat"]["shown"] == arms["A"]["shown"], "A reference moved")
        candidates[q] = sorted(set(survey[q]).union(*(r["shown"] for r in arms.values())))
    return rows, candidates
