"""Open prior questions only for debugging. Never combine with prospective result estimates."""

from pathlib import Path

from .common import BASE, read, save

HOME = BASE / "dev"


def items():
    from research.maker_workflows.synthesis.mapping_draw import cases

    d = read(Path(".cache/work/synthesis/published/evidence.json"))
    return {"pairs": cases(review=True), "design": d["tasks"]["makers"], "open": d["tasks"]["open"]}


def issue():
    groups = items()
    cases = {}
    for j, group in enumerate(groups.values(), 1):
        for q, t in sorted(group.items()):
            key = f"dev{j}{q}"
            cases[key] = dict(genre=t["genre"], query=t["question"])
    # The first 12 of each sort are for syntax and cost only. Keep fixed, including failures.
    for batch in ["trial", "full"]:
        mix = {
            k: t
            for k, t in cases.items()
            if batch == "full" or sorted(a for a in cases if a.startswith(k[:4])).index(k) < 12
        }
        save(HOME / batch / "inputs.json", mix)
        print("Development", batch, len(mix))


if __name__ == "__main__":
    issue()
