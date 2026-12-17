"""No semantic ranking feedback. Only evaluate deployment substitutes on old queries."""

from research.maker_workflows.architecture.common import check, digest, read, save
from research.maker_workflows.vector_backends import score
from research.maker_workflows.vector_backends.bench import Inputs
from research.maker_workflows.vector_backends.replay import replay
from research.maker_workflows.vector_backends.workload import DATA

from .compare import BASE, verify


def gate(row, hybrid, baseline):
    return (
        row["short"] == 0
        and row["severe"] == 0
        and all(t["losses"] == 0 for t in hybrid.values())
        and all(row[q] <= 0.80 * baseline[q] for q in ("median", "p95"))
    )


def main():
    seed = verify()
    data = Inputs(DATA)
    matrix, truth = score.reference(data)
    outcome = {}
    orders = []
    for rep in (0, 1):
        datafile = read(BASE / f"run-{rep}.json")
        check(datafile["seed"] == seed, "Incorrect inputs")
        check(
            all(sum(g.values()) == 1344 for g in datafile["counts"].values()),
            "Incomplete plan check",
        )
        metrics = score.score(data, matrix, truth, datafile)
        hybrid = replay(datafile["ranks"])
        summary = {}
        for k, values in metrics.items():
            summary[k] = dict(
                all=score.aggregate(values.values()),
                **{
                    task: score.aggregate(v for v in values.values() if v["label"] == task)
                    for task in score.SCOPES
                },
            )
        for k, detail in summary.items():
            row = detail["all"]
            outcome.setdefault(k, []).append(gate(row, hybrid[k], summary["numpy"]["all"]))
            print(
                rep,
                k,
                row["short"],
                row["severe"],
                round(row["recall"], 6),
                round(row["median"], 4),
                round(row["p95"], 4),
                hybrid[k]["8"]["found"],
                hybrid[k]["24"]["found"],
            )
        save(
            BASE / f"summary-{rep}.json",
            dict(stats=summary, hybrid=hybrid, plans=datafile["counts"]),
        )
        orders.append(datafile["ranks"])
    changes = {k: sum(orders[0][k][i] != orders[1][k][i] for i in truth) for k in outcome}
    decision = dict(eligible={k: all(v) for k, v in outcome.items()}, changed=changes, seed=seed)
    save(BASE / "decision.json", decision)
    print("Decision", decision, digest(decision))


if __name__ == "__main__":
    main()
