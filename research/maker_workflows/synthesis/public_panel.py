"""New independent readings of previously unlabelled released statements. Hide ranks and methods."""

from random import Random

from funatlas.studio import snapshot
from funatlas.studio.statement_search import weave

from .archive import PRIVATE, home
from .cohort import PAST, ROOT, development, fingerprint, immutable, read, require
from .raw_panel import grades, summarize


def lists():
    old = read(ROOT / "pilot/lists.json")
    alternative = read(ROOT / "pilot/proposed.json")
    selected = read(ROOT / "pilot/selected.json")
    found = {}
    for q, row in selected.items():
        r = old[q]
        alt = alternative[q]
        merged = list(
            dict.fromkeys(
                [
                    *row["selected"],
                    *weave(row["added"], r["anchored"], r["semantic"], alt["complementary"]),
                ]
            )
        )
        for name, keys in {
            "A": r["anchored"],
            "S": r["semantic"],
            "B": alt["contextual"],
            "C": alt["complementary"],
            "D": alt["viewpoints"],
            "E0": row["final"],
            "E": merged,
        }.items():
            found.setdefault(name, {})[q] = keys[:8]
    return found


def issue_public(pack, tasks, arms, prior):
    name = "published"
    home()
    folder = PRIVATE / name
    immutable(folder / "arms.json", arms)
    outstanding = {
        q: sorted(
            {rows[q][j] for rows in arms.values() for j in range(len(rows[q]))} - set(prior[q])
        )
        for q in tasks
    }
    for who in ("one", "two"):
        rng = Random(fingerprint([arms, who]))
        ids = {}
        order = [q for q in tasks if outstanding[q]]
        rng.shuffle(order)
        panel = []
        for i, q in enumerate(order, 1):
            code = f"p{i:02}"
            keys = outstanding[q].copy()
            rng.shuffle(keys)
            mapping = {chr(65 + i): k for i, k in enumerate(keys)}
            require(len(keys) <= 26, "Panel too large")
            ids[code] = dict(q=q, codes=mapping)
            panel.append(
                dict(
                    id=code,
                    question=tasks[q]["question"],
                    passages={c: pack.notes[k].statement for c, k in mapping.items()},
                )
            )
        immutable(folder / f"{who}-ids.json", ids)
        immutable(folder / who / "panel.json", panel)
        print(who, len(panel), sum(len(r["passages"]) for r in panel), fingerprint(panel))


def marks():
    tasks = development()
    old = read(PAST / "exposure/score.json")["cases"]
    return {q: old[q]["grades"] for q in tasks}


def merged():
    prior = marks()
    for q, rows in grades("published").items():
        require(not set(rows) & set(prior[q]), "Repeated judgment")
        prior[q].update(rows)
    return prior


if __name__ == "__main__":
    arms = lists()
    if (PRIVATE / "published/two/grades.tsv").exists() and (
        PRIVATE / "published/one/grades.tsv"
    ).exists():
        data = summarize(merged(), arms)
        immutable(ROOT / "pilot/broader.json", data)
    else:
        issue_public(snapshot.load().pack, development(), arms, marks())
