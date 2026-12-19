"""Direct enumeration over terminal receipts independent of the MCP traversal."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass

from ..secondary import digest, require


@dataclass(frozen=True)
class Turn:
    score: int
    actions: tuple[str, ...]
    won: bool | None


def direct(table, h, *, prefer="larger"):
    """Index routes using button-name tuples, preserving all members of every tie."""
    leaves = {p for p, r in table.items() if r.won is not None}
    wins = {p for p in leaves if table[p].won}
    require(set(table) == {p[:i] for p in leaves for i in range(len(p) + 1)}, "Unknown nodes")
    extensions = defaultdict(list)
    for p in sorted(leaves, key=lambda p: (len(p), p)):
        for i in range(len(p) + 1):
            extensions[p[:i]].append(p)
    positions = {}
    for p, r in sorted(table.items(), key=lambda z: (len(z[0]), z[0])):
        if not r.actions:
            continue
        wins_by_action = {a: [v for v in extensions[(*p, a)] if v in wins] for a in r.actions}
        live = sorted(k for k, v in wins_by_action.items() if v)
        scores = {}
        for a in r.actions:
            ends = extensions[(*p, a)]
            require(ends, "Missing ending")
            values = [table[v[: len(p) + h]].score for v in ends]
            scores[a] = (max if prefer == "larger" else min)(values)
        optimum = (max if prefer == "larger" else min)(scores.values())
        top = sorted(k for k, v in scores.items() if v == optimum)
        retained = set(top) & set(live)
        if not live:
            label = "closed"
        elif len(live) == len(r.actions):
            label = "all_live"
        elif not retained:
            label = "all_leaders_close"
        elif len(retained) < len(top):
            label = "mixed_leaders"
        else:
            label = "leaders_live"
        equal = any(scores[a] == scores[b] for a in live for b in r.actions if b not in live)
        positions[p] = dict(live=live, leaders=top, scores=scores, status=label, equal=equal)
    results = {}
    for p in sorted(leaves):
        greedy = all(a in positions[p[:i]]["leaders"] for i, a in enumerate(p))
        success = p in wins
        row = dict(success=success, maximizes=greedy)
        if not success and wins:
            # Compare each win directly with the attempted ending, without reading live labels.
            eligible = []
            for alternative in wins:
                i = next(j for j, (a, b) in enumerate(zip(p, alternative, strict=False)) if a != b)
                eligible.append((i, alternative))
            last = max(i for i, _ in eligible)
            choices = sorted((v for j, v in eligible if j == last), key=lambda v: (len(v), v))
            isolated = [v for v in choices if v[last + 1 :] == p[last + 1 :]]
            row.update(
                move=last + 1,
                prefix=p[:last],
                failed=p[: last + 1],
                winning=choices[0],
                unchanged=isolated,
                doomed=len(extensions[p[: last + 1]]),
                alternatives=len(choices),
            )
        results[p] = row
    return positions, results


def summary(table, maximum):
    by_depth = defaultdict(Counter)
    distribution = Counter()
    repairs = Counter()
    profiles = {}
    examples = {}
    layers = {}
    labels = None
    losses = {}
    for h in range(1, maximum + 1):
        rows, receipts = direct(table, h)
        if h == 1:
            for p, row in rows.items():
                by_depth[str(len(p) + 1)][str(len(row["live"]))] += 1
                if row["status"] in ("all_leaders_close", "mixed_leaders"):
                    examples.setdefault(row["status"], "".join(p))
            for p, ending in receipts.items():
                if "move" in ending:
                    n = str(ending["move"])
                    distribution[n] += 1
                    repairs[n] += int(bool(ending["unchanged"]))
                    losses["".join(p)] = {k: v for k, v in ending.items() if k != "maximizes"}
            earliest = min(losses, key=lambda k: (losses[k]["move"], k), default=None)
            if earliest is not None:
                examples["first_lost"] = earliest
        leaders = {p: row["status"] for p, row in rows.items()}
        levels = Counter(leaders.values())
        shifts = (
            Counter()
            if labels is None
            else Counter(
                labels[p] + ">" + outcome for p, outcome in leaders.items() if labels[p] != outcome
            )
        )
        labels = leaders
        profiles[str(h)] = dict(
            statuses=dict(levels),
            equal=sum(r["equal"] for r in rows.values()),
            shifts=dict(shifts),
            wins=sum(r["success"] and r["maximizes"] for r in receipts.values()),
            losses=sum(not r["success"] and r["maximizes"] for r in receipts.values()),
        )
        layers[str(h)] = {"".join(k): v for k, v in rows.items()}
    require(len({len(k) for k in losses}) <= 1, "Fixed-horizon games only")
    return dict(
        levels={k: dict(v) for k, v in by_depth.items()},
        closing_move=dict(distribution),
        same_suffix=dict(repairs),
        failures=len(losses),
        wins=sum(v.won is True for v in table.values()),
        profiles=profiles,
        examples=examples,
        diagnostics=digest(layers),
        recoveries=digest(losses),
    )
