"""Independent order-of-utilities reference. Never solve an inequality with the product method."""

from __future__ import annotations

from collections import Counter
from fractions import Fraction
from itertools import pairwise, product
from pathlib import Path
from random import Random

from funatlas.studio.action_tradeoffs import Tradeoff, inspect_tradeoffs
from research.maker_workflows.architecture.common import check, digest, fingerprint, save

LAB = Path(".cache/work/action_tradeoffs")
HERE = Path("research/maker_workflows/action_tradeoffs")
APP = Path("src/funatlas/studio/action_tradeoffs.py")


def probe_weights():
    # Outcomes are in {-1,0,1}. For at most two rows the gap at either
    # endpoint sums to an integer between -4 and 4. A crossing must have
    # reduced denominator <= 8. Probe all crossings and one interior point
    # of every resulting open region.
    boundaries = sorted({Fraction(i, n) for n in range(1, 9) for i in range(n + 1)})
    return sorted(boundaries + [(a + b) / 2 for a, b in pairwise(boundaries)])


def patterns():
    for m, n in [(3, 1), (2, 2)]:
        for points in product((-1, 0, 1), repeat=2 * m * n):
            yield m, n, points, points
    rng = Random(70019)
    for _ in range(512):
        lo = tuple(rng.choice((-1, 0)) for _ in range(8))
        yield 2, 2, lo, tuple(x + 1 for x in lo)


def expected(m, n, lo, hi, weights):
    """Complete enumeration of every extreme assignment, case and rational probe."""
    corners = list(product(*[sorted({x, y}) for x, y in zip(lo, hi, strict=True)]))
    refs = [[[] for _ in range(4)] for _ in range(m)]
    for f in weights:
        a, b = f.numerator, f.denominator - f.numerator
        scores = [[] for _ in range(m)]
        for pt in corners:
            sample = [
                [a * pt[2 * (i * m + k)] + b * pt[2 * (i * m + k) + 1] for k in range(m)]
                for i in range(n)
            ]
            total = [sum(s[k] for s in sample) for k in range(m)]
            for j in range(m):
                biggest = max(total[rival] for rival in range(m) if rival != j)
                gaps = [s[j] - max(s[rival] for rival in range(m) if rival != j) for s in sample]
                scores[j].append((total[j] - biggest, min(gaps)))
        for j, results in enumerate(scores):
            for u, column in enumerate(zip(*results, strict=True)):
                refs[j][u * 2].append(max(column))
                refs[j][u * 2 + 1].append(min(column))
    return refs, len(corners)


def assess(m, n, lo, hi, weights, summary):
    names = "xyz"[:m]

    def form(pos):
        left = lo[2 * pos : 2 * pos + 2]
        right = hi[2 * pos : 2 * pos + 2]
        return left if left == right else dict(low=left, high=right)

    rows = [
        dict(
            name=str(i), seen="same", options={key: form(i * m + j) for j, key in enumerate(names)}
        )
        for i in range(n)
    ]
    request = Tradeoff.model_validate(dict(axes=["a", "b"], horizon="one", samples=rows))
    output = inspect_tradeoffs(request).menus[0]
    reference, corners = expected(m, n, lo, hi, weights)
    summary.update(
        dict(decisions=1, assignments=corners, actions=m, preference_checks=corners * len(weights))
    )
    for j, action in enumerate(output.options):
        check(action.action == names[j], "Ordering")
        fields = (
            action.possible_mean,
            action.guaranteed_mean,
            action.possible_each,
            action.guaranteed_each,
        )
        for field_id, (result, raw) in enumerate(zip(fields, reference[j], strict=True)):
            valid = [f for f, score in zip(weights, raw, strict=True) if score >= 0]
            check(bool(result) == bool(valid), "Feasibility")
            summary["intervals"] += 1
            if not valid:
                summary["empty"] += 1
                continue
            check(
                Fraction(result.lower) == min(valid) and Fraction(result.upper) == max(valid),
                "Bounds",
            )
            check(bool(result.strict_witness) == (max(raw) > 0), "Incorrect strict preference")
            if result.strict_witness:
                w = Fraction(result.strict_witness)
                check(expected(m, n, lo, hi, [w])[0][j][field_id][0] > 0, "Bad witness")
                summary["witnesses"] += 1
        for k, competitor in enumerate(names):
            if k != j:
                weak = all(
                    lo[2 * (i * m + k) + h] >= hi[2 * (i * m + j) + h]
                    for i, h in product(range(n), range(2))
                )
                strong = any(
                    lo[2 * (i * m + k) + h] > hi[2 * (i * m + j) + h]
                    for i, h in product(range(n), range(2))
                )
                check((competitor in action.dominated_by) == (weak and strong), "Dominance")
                summary["dominance_checks"] += 1


def run():
    weights = probe_weights()
    pins = {str(p): fingerprint(p) for p in (APP, HERE / "oracle.py", HERE / "method.md")}
    counts = Counter()
    for i, case in enumerate(patterns()):
        assess(*case, weights, counts)
        if i % 1000 == 999 or (i >= 7290 and i % 64 == 63):
            print(i + 1, flush=True)
    result = dict(total=counts, probes=len(weights), versions=pins)
    save(LAB / "checks.json", result)
    print(result, digest(result))


if __name__ == "__main__":
    run()
