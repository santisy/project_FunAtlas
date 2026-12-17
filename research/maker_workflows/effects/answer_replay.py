"""Keep possible input routes separate from the original blinded answer grades."""

from collections import Counter
from pathlib import Path

from research.evidence_loop.editions import HERE
from research.evidence_loop.meter import read
from research.evidence_loop.panels import FACTS, factual
from research.evidence_loop.score import load, paired

from .answer_choice import Answer, Choice, choose
from .panel import canonical, sha


def archive(folder):
    """Attach the recorded status and token counts without exposing the grading guide to choose()."""
    base = (
        Path(".cache/v05") / ("dev" if folder.name == "development" else "prospective") / "accounts"
    )
    import json

    cases = [json.loads(line) for line in (folder / "facts-panel.jsonl").read_bytes().splitlines()]
    factual(cases, base, folder)
    editions = read(folder / "index-check.json")
    saved = {}
    for case in cases:
        q = case["id"]
        raw = {arm: read(base / q / (arm + "-judged.json")) for arm in FACTS}
        saved[q] = {}
        for arm, data in raw.items():
            if data["edition"] != editions["child" if arm == "expanded" else "parent"]:
                raise ValueError("Wrong answer edition")
            if not data["receipts"] or data["receipts"][0] != raw["fixed"]["receipts"][0]:
                raise ValueError("Answers do not share a plan")
            saved[q][arm] = dict(
                status=data["status"],
                offered=data["retrieved"],
                cited=[s["key"] for s in data["sources"]],
                receipts=[
                    {
                        k: r[k]
                        for k in (
                            "stage",
                            "input_sha256",
                            "prompt_tokens",
                            "completion_tokens",
                            "cache_hits",
                        )
                    }
                    for r in data["receipts"]
                ],
            )
    return saved


def routes(rows):
    options = {
        name: Answer(r["status"], tuple(r["offered"]), tuple(r["cited"]))
        for name, r in rows.items()
    }
    return {
        **{arm: Choice(arm, (arm,)) for arm in FACTS},
        "fallback": choose(options["fixed"], options["standard"]),
        "with_targeted": choose(options["fixed"], options["standard"], options["expanded"]),
    }


def budget(paths, rows):
    receipts = {}
    for arm in paths:
        for entry in rows[arm]["receipts"]:
            k = entry["input_sha256"]
            if receipts.setdefault(k, entry) != entry:
                raise ValueError("Conflicting shared cost")
    return {
        "calls": len(receipts),
        "prompt": sum(r["prompt_tokens"] for r in receipts.values()),
        "generated": sum(r["completion_tokens"] for r in receipts.values()),
        "cached": sum(r["cache_hits"] for r in receipts.values()),
    }


def score(folder, saved, reader):
    chosen = {q: routes(row) for q, row in saved.items()}
    if folder.name == "prospective":
        windows = read(folder / "windows.json")
        if windows != {
            q: {a: {k: r[k] for k in ("status", "offered", "cited")} for a, r in arms.items()}
            for q, arms in saved.items()
        }:
            raise ValueError("Unmatched candidates")
    labels = load(folder, "facts", reader)
    if any(arms.keys() != saved.keys() for arms in labels.values()):
        raise ValueError("Incomplete input")
    output = {}
    for strategy in next(iter(chosen.values())):
        counts = Counter()
        details = {}
        for q, options in chosen.items():
            route = options[strategy]
            entry = saved[q][route.use]
            grade = labels[route.use][q]
            if len(grade["answer"]["citations"]) != len(entry["cited"]):
                raise ValueError("Citation count drift")
            marks = grade["scores"]
            counts.update(marks)
            charges = budget(route.read, saved[q])
            counts.update(charges)
            counts["citations"] += len(entry["cited"])
            counts["claims_without_pass"] += int(
                entry["status"] == "explanation" and not marks["passed"]
            )
            details[q] = dict(
                arm=route.use,
                read=list(route.read),
                answer=sha(canonical(grade["answer"])),
                scores=marks,
                **charges,
            )
        output[strategy] = dict(counts=dict(counts), cases=details)

    def flags(method):
        return {q: r["scores"]["passed"] for q, r in output[method]["cases"].items()}

    return {
        "strategies": output,
        "paired": {
            f"{t}_vs_{c}": paired(flags(c), flags(t))
            for t, c in (
                ("fallback", "fixed"),
                ("fallback", "standard"),
                ("with_targeted", "fallback"),
            )
        },
    }


def evaluate():
    for name in ("development", "prospective"):
        folder = HERE / name
        data = archive(folder)
        for reader in ("a",) if name == "development" else ("a", "b"):
            result = score(folder, data, reader)
            print(name, reader)
            for arm, values in result["strategies"].items():
                counts = values["counts"]
                print(
                    arm,
                    {
                        k: counts[k]
                        for k in (
                            "passed",
                            "bounded_partial",
                            "unsupported",
                            "claims_without_pass",
                            "calls",
                            "prompt",
                            "generated",
                        )
                    },
                )
            print(result["paired"])


if __name__ == "__main__":
    evaluate()
