"""Reproduce approved inputs and draw a release audit only after a complete extraction."""

import argparse
from collections import Counter
from pathlib import Path

from research.label_recovery.panel import check, same_or_new

from . import audit_table, breadth, entailment, expansion, work
from .claim_audit import sample
from .claim_report import AUDITS
from .inventory import resolve
from .queue import file_hash
from .receipts import canonical, digest

# A combined cohort is never re-cut in response to reader judgments.
GROUPS = {
    "reach": ("coverage", 11, 16),
    "remainder": ("coverage", 27, None),
    "depth": ("depth", 0, None),
    "tail": ("tail", 0, None),
    "earlier": ("earlier", 0, None),
}
PLAN = Path(__file__).with_name("release-plan.md")


def selection(name):
    wave, start, take = GROUPS[name]
    return wave, (("priority", start, take),)


def protocol(name):
    return dict(
        wave=GROUPS[name][0],
        section=list(GROUPS[name][1:]),
        protocol=file_hash(PLAN),
        workflow=file_hash(Path(__file__)),
        fetch=file_hash(Path(breadth.__file__)),
        evaluation=file_hash(Path(entailment.__file__)),
        method=work.method(),
        batch=file_hash(expansion.PUBLIC / (GROUPS[name][0] + ".json")),
    )


def adjudicate(results, checks):
    """Apply the additional test without changing original outcomes or rewriting claims."""
    annotated = []
    check({r["key"] for r in results if "checked" in r} == checks.keys(), "Incomplete scope test")
    for record in results:
        item = dict(record)
        if "checked" in item:
            r = checks[item["key"]]
            check(r["key"] == item["key"] and item["outcome"] == "supported", "Wrong scope source")
            if r["verdict"] == "ok":
                check(
                    r.get("checks") == {k: "yes" for k in entailment.CRITERIA}
                    and "hold" not in r
                    and "request" in r,
                    "Scope test is incomplete",
                )
            else:
                item.pop("checked")
                item["outcome"] = "scope-" + r["verdict"]
        annotated.append(item)
    return annotated


def freeze(name, refs, results, binding, checks):
    final = adjudicate(results, checks)
    source = dict(binding)
    source.update(protocol(name))
    check(
        all(binding[k] == source[k] for k in binding)
        and all(r["route"] == "prioritize" for r in refs),
        "Inconsistent production population",
    )
    source.update(
        scope=file_hash(breadth.scope_file(name)),
        dispositions=dict(Counter(r["verdict"] for r in checks.values())),
        final=dict(Counter(r["outcome"] for r in final)),
    )
    path = AUDITS / (name + "-sources.json")
    same_or_new(path, canonical(source) + b"\n")
    return path, final


def draw(name, path, refs, final):
    groups = {"passed": [], "held": []}
    for ref, record in zip(refs, final, strict=True):
        check(record["key"] == ref["item"], "Mismatched draw source")
        if "proposal" in record:
            groups["passed" if "checked" in record else "held"].append((ref, record))
    sections = {}
    for k, n in (("passed", 160), ("held", 40)):
        # Resolve only the selected private passages. sample() repeats the ordering and masks.
        ordered = sorted(
            groups[k],
            key=lambda pair: digest(f"FunAtlas/audit/{name}/draw/{pair[1]['key']}".encode()),
        )
        cases = [
            dict(key=r["key"], card=r["proposal"], passage=resolve(ref)["passage"])
            for ref, r in ordered[:n]
        ]
        sections[k] = (cases, len(cases))
    sample(name, sections, [path])


def prepare(name, *, live=False, workers=6, packet=True):
    refs, results, binding = breadth.fetch(*selection(name))
    checks = breadth.inspect_scope(name, refs, results, live=live, workers=workers)
    path, final = freeze(name, refs, results, binding, checks)
    if packet:
        draw(name, path, refs, final)
    return refs, final, checks


def warm(name, start, take, *, workers):
    """Perform the identical sentence checks on complete blocks ahead of the offline release replay."""
    wave, base, count = GROUPS[name]
    check(
        start >= base and take > 0 and (count is None or start + take <= base + count),
        "Outside population",
    )
    refs, results, _ = breadth.fetch(wave, (("priority", start, take),), replay=False)
    checks = breadth.scopes(refs, results, live=True, workers=workers)
    print(name, start, take, len(refs), dict(Counter(r["verdict"] for r in checks)))


def run(action, name, *, live=False, workers=6, start=None, take=None):
    if action == "warm":
        check(live and start is not None and take is not None, "Expected a live block range")
        return warm(name, start, take, workers=workers)
    check(start is None and take is None and (not live or action == "packet"), "Invalid invocation")
    refs, final, _ = prepare(name, live=live, workers=workers)
    if action == "audit":
        audit = audit_table.export(name, refs, final)
        print(name, audit["groups"]["all"], audit["qualified"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("warm", "packet", "audit"))
    cli.add_argument("name", choices=GROUPS)
    cli.add_argument("--live", action="store_true")
    cli.add_argument("--start", type=int)
    cli.add_argument("--take", type=int)
    cli.add_argument("--workers", type=int, choices=range(1, 41), default=6)
    run(**vars(cli.parse_args()))
