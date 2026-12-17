"""Record the downstream consequences of shipping a design.

The scorer never imports the engine. Every term is computable from the tapes
alone. Stress tests evaluate transfer to eight further deals from the same game.
"""

from collections import Counter, defaultdict
from itertools import product

from .games import CODES, MORE, VISIBLE, Board
from .play import traces


def policies(rows, memory):
    """Enumerate opening assignments. Last decisions are independent within an assignment."""
    cues = sorted({r[0] for r in rows})
    best = 0
    for setup in product((0, 1), repeat=len(cues)):
        first = dict(zip(cues, setup, strict=True))
        successes = defaultdict(lambda: [0, 0, 0])
        for start, clue0, wins0, clue1, wins1 in rows:
            move = first[start]
            clue, wins = (clue1, wins1) if move else (clue0, wins0)
            buckets = successes[(start if memory else None, move, clue)]
            for action in range(3):
                buckets[action] += (wins >> action) & 1
        best = max(best, sum(max(s) for s in successes.values()))
    return best


def cues(rows):
    return policies(rows, False), policies(rows, True)


def points(rows):
    totals = [(sum(a[0] for a in col), sum(a[1] for a in col)) for col in zip(*rows, strict=True)]
    counts = [0] * 3
    value = 0
    for k in range(11):
        payoffs = [x * k + y * (10 - k) for x, y in totals]
        high = max(payoffs)
        if payoffs.count(high) == 1:
            counts[payoffs.index(high)] += 1
        value += high
    return sum(c > 0 for c in counts), min(counts), value


def compare(game: Board, version, *, stress=False):
    cases = range(VISIBLE, VISIBLE + MORE) if stress else range(VISIBLE)
    replays = traces(game, version, cases)
    evaluate = cues if game.signals else points
    scores = {code: evaluate(rows) for code, rows in replays.items()}
    best = max(scores.values())
    return scores, [code for code in CODES if scores[code] == best]


def diagnose(seed, n=24):
    from .games import GENRES, board

    for g in GENRES:
        counts = Counter()
        summary = Counter()
        for group in range(n):
            game = board(seed, g, group)
            versions = [compare(game, v) for v in (0, 1)]
            counts.update(len(h) for s, h in versions)
            for s, h in versions:
                summary["baseline best"] += int("A" in h)
                summary["first separable"] += int(len({val[0] for val in s.values()}) > 1)
                summary["single best"] += int(len(h) == 1)
                summary["choice through ties"] += int(len({val[0] for val in s.values()}) == 1)
                summary["default regret"] += s[h[0]][0] - s["A"][0]
            before, after = [set(h) for _, h in versions]
            summary["revision disjoint"] += int(not before & after)
            summary["revision diff"] += int(before != after)
        print(g, sorted(counts.items()), dict(summary))


if __name__ == "__main__":
    diagnose("obsolete calibration specimens")
