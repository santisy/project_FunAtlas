"""Convert public button histories into generic path observations, then audit against all leaves."""

from __future__ import annotations

import re
from collections import Counter

from ..common import check, digest, fingerprint, read, save
from .browser import LAB, UNITS, controls, structure
from .examples import quantity
from .paths import Paths, analyze, graph, solve


def action(button):
    # The label contains the displayed action name, not a hidden card ID.
    title = button["label"].split(".", 1)[0]
    if title.startswith("Add "):
        title = title[4:].split(" for ", 1)[0]
    return title.lower().replace(" ", "-")


def paths(data):
    structure(data)
    names = {"": []}
    for parent in sorted(data["nodes"]):
        for key, button in controls(data["nodes"], parent):
            names[key] = [*names[parent], action(button)]
    return names


def build_request(data, file, revision, focus=""):
    mapping = paths(data)
    positions = [
        dict(
            path=mapping[p],
            actions=[action(b) for b in n["menu"]],
            state={k: quantity(n[k], unit) for k, unit in UNITS.items()},
        )
        for p, n in data["nodes"].items()
    ]
    return Paths(
        revision=revision,
        origin="replay_reference",
        artifact=file,
        goal=dict(field="distance", op="ge", value=quantity(22, "km")),
        signal=dict(field="distance", unit="km", prefer="larger"),
        positions=positions,
        focus=mapping[focus],
    )


def hints(data):
    """A conditional statement can be correct in one branch. Check the number when available."""
    nodes = data["nodes"]
    checks = []
    for p in sorted(nodes):
        if len(p) in (2, 5, 6):
            continue
        for child, button in controls(nodes, p):
            label = button["label"]
            hint = re.search(r"Next, (\d+) fuel\. (\w+) (\d+) km\.$", label)
            flies = re.search(r"Then (\w+) flies (\d+) km at (\d+) fuel\.$", label)
            leaves = re.search(r"Then (\w+) leaves (\d+) fuel\.$", label)
            ride = re.search(r"Then ride (\d+) km on empty\.$", label)
            if hint:
                name = hint[2].lower()
                expected = dict(start=int(hint[1]), gain=int(hint[3]))
            elif flies:
                name = flies[1].lower()
                expected = dict(start=int(flies[3]), gain=int(flies[2]))
            elif leaves:
                name = leaves[1].lower()
                expected = dict(end=int(leaves[2]))
            elif ride:
                # Unnamed move. Test existence only, without asserting card identity.
                name = None
                expected = dict(start=0, gain=int(ride[1]))
            else:
                raise ValueError("Undecoded forward hint")
            next_nodes = [child] if len(child) != 2 else [k for k, _ in controls(nodes, child)]
            options = {}
            for q in next_nodes:
                seen = []
                for key, card in controls(nodes, q):
                    if name and action(card) != name:
                        continue
                    seen.append(
                        dict(
                            start=nodes[q]["fuel"],
                            end=nodes[key]["fuel"],
                            gain=nodes[key]["distance"] - nodes[q]["distance"],
                        )
                    )
                if not seen:
                    options[q] = "absent"
                else:
                    matches = any(all(v[k] == value for k, value in expected.items()) for v in seen)
                    options[q] = "matches" if matches else "inconsistent"
            statuses = set(options.values())
            outcome = {
                frozenset(["matches"]): "applies",
                frozenset(["absent", "matches"]): "conditional",
            }.get(frozenset(statuses), "unsupported")
            checks.append(
                dict(after=child, named=name, prediction=expected, observed=options, result=outcome)
            )
    return dict(
        statements=dict(Counter(r["result"] for r in checks)),
        branches=dict(Counter(v for r in checks for v in r["observed"].values())),
        rows=checks,
    )


def audit(data, request):
    """Use the recorded receipt, not the analyzer's distance test, as the second oracle."""
    names = paths(data)
    n = data["nodes"]
    leaves = {k: s for k, s in n.items() if s["result"]}
    positions, edges = graph(request.positions)
    totals = solve(request.goal, positions, edges)
    check(len(names) == len(positions) == len(totals), "Tree size mismatch")
    decisions = {}
    expected = Counter()
    for p, prefix in sorted(names.items()):
        endings = {i: s for i, s in leaves.items() if i.startswith(p)}
        wins = [i for i, s in endings.items() if s["result"] == "delivered"]
        tally = totals[tuple(prefix)]
        check(tally.status == ("reachable" if wins else "closed"), "Reachability disagreement")
        check(tally.reached == len(wins) and not tally.gaps, "Wrong winning count")
        check(tally.missed == len(endings) - len(wins), "Wrong losing count")
        example = min((names[i] for i in wins), key=lambda x: (len(x), x), default=None)
        check(tally.witness == example, "Wrong continuation")
        furthest = max(item["distance"] for item in endings.values())
        best = min(k for k, item in endings.items() if item["distance"] == furthest)
        decisions[p] = dict(
            won=len(wins),
            endings=len(endings),
            furthest=furthest,
            best=best,
            closing=[],
            trap=None,
        )
        if not wins or p in leaves:
            continue
        children = {k[: len(p) + 1] for k in endings}
        closed = sorted(k for k in children if not any(i.startswith(k) for i in wins))
        if not closed:
            continue
        decisions[p]["closing"] = closed
        top = max(n[k]["distance"] for k in children)
        leaders = [k for k in children if n[k]["distance"] == top]
        expected["mixed"] += 1
        if any(k in closed for k in leaders):
            tag = "unique" if len(leaders) == 1 else "tied"
            decisions[p]["trap"] = tag
            expected[tag] += 1
    out = analyze(request, request.revision)
    check(
        (out.unique_best_closes, out.tied_best_includes_closed, out.decisions_with_loss)
        == (expected["unique"], expected["tied"], expected["mixed"]),
        "Wrong immediate decisions",
    )
    reverse = {tuple(v): k for k, v in names.items()}
    chosen = reverse[tuple(out.example.path)] if out.example else None
    return dict(
        report=out.model_dump(),
        positions=decisions,
        first_unique=chosen,
        hints=hints(data),
    )


def load(opening, revision):
    path = LAB / f"sky-{opening}.json"
    data = read(path)
    check(data["opening"] == opening, "Wrong file")
    return data, build_request(data, fingerprint(path), revision)


if __name__ == "__main__":
    summaries = {}
    for start in [5, 6]:
        data, req = load(start, digest(["sky-post", start]))
        r = audit(data, req)
        summaries[str(start)] = r
        print(
            start,
            "paths",
            len(r["positions"]),
            "first example",
            r["first_unique"],
            {k: v for k, v in r["report"].items() if type(v) is int},
            r["hints"]["statements"],
            r["hints"]["branches"],
        )
    save(LAB / "paths.json", summaries)
