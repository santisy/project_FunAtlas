"""Export question-only inputs for the previous development cases. No hidden targets."""

from pathlib import Path

from research.maker_workflows.architecture.common import check, read, save

DEST = Path(".cache/work/interaction")
DEV = Path(".cache/work/architecture/dev")


def prepare(label):
    home = DEV / label
    spec = read(home / "inputs.json")
    approved = read(home / "compare/sources.json")
    check(set(spec) == set(approved), "Unmatched legacy rows")
    inputs = {}
    for q, t in spec.items():
        plan = approved[q]["plan"]
        check(set(t) == {"genre", "query"}, "Label exposed")
        inputs[q] = dict(
            genre=t["genre"], query=t["query"], parts=plan["parts"], search=plan["search"]
        )
    save(DEST / label / "requests.json", inputs)
    print("Request-only file", label, len(inputs))


if __name__ == "__main__":
    prepare("client")
    prepare("full")
