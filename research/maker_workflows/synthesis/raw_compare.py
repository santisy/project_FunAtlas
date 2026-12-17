"""Report source opportunities separately from completed answers, with cross-method deduplication."""

from funatlas.studio import snapshot

from .archive import PRIVATE
from .archive_search import load
from .cohort import development, immutable, read, require
from .provenance import evaluate
from .raw_panel import baseline, grades, summarize


def prior(names):
    votes = {}
    arms = {}
    for name in names:
        panel = grades(name)
        for q, row in panel.items():
            current = votes.setdefault(q, {})
            require(current.keys().isdisjoint(row.keys()), "Collision in grade reuse")
            current.update(row)
        new = read(PRIVATE / name / "arms.json")
        require(new.keys().isdisjoint(arms), "Repeated method")
        arms.update(new)
    return votes, arms


def run():
    tasks = development()
    ratings, arms = prior(["initial", "alternative"])
    results = summarize(ratings, arms)
    immutable(PRIVATE / "alternative/report.json", results)
    groups = load("development", tasks)
    _, original = baseline()
    pool = {}
    for q in tasks:
        items = {h.key: h for h in original[q] + [h for lst in groups[q].values() for h in lst]}
        pool[q] = [items[k] for k in ratings[q]]
    evaluate("alternative", pool, ratings, snapshot.load().pack)
    for arm, qs in results.items():
        print(arm, ",".join(sorted(q for q, summary in qs.items() if summary["direct"])))


if __name__ == "__main__":
    run()
