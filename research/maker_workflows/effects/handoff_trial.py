"""Present one existing edition per question to each maker. Check selections against the pack."""

from collections import Counter
from dataclasses import asdict

from research.evidence_loop.holdout import sample
from research.evidence_loop.score import paired

from .consumer import parse
from .handoff import inspect_selection, offer
from .panel import ARMS, canonical, sha


def deal(seed, database, windows):
    def alias(*parts):
        return sha(canonical([seed, *parts]))[:14]

    rows = sample("maker", public=True)
    packets = [{}, {}]
    offers = {}
    for i, case in enumerate(sorted(rows, key=lambda r: alias("assign", r["id"]))):
        q = case["id"]
        offers[q] = {}
        for j, ed in enumerate(ARMS):
            side = (i + j) % 2
            masked = alias("order", side, q)
            keys = windows[ed]["cases"][q]["checked"]
            if windows[ed]["revision"] != database[ed].revision:
                raise ValueError("Incompatible handoff edition")
            current = offer(
                database[ed], case["question"], case["genre"], tuple(keys), excluded=frozenset()
            )
            offers[q][ed] = {"offered": keys, "binding": current.binding}
            data = dict(
                id=masked, question=case["question"], accounts=[asdict(a) for a in current.accounts]
            )
            packets[side][masked] = (q, ed, data)
    data = []
    for side in packets:
        if len(side) != len(rows):
            raise ValueError("Mask collision")
        raw = b"".join(canonical(side[k][2]) + b"\n" for k in sorted(side))
        data.append((raw, {k: side[k][:2] for k in sorted(side)}))
    return data, offers


def score(seed, database, windows, ballots, ratings):
    groups, offers = deal(seed, database, windows)
    selections = {}
    for output, (_, mapping) in zip(ballots, groups, strict=True):
        votes = parse(mapping, output, offers)
        if votes.keys() & selections.keys():
            raise ValueError("Duplicate output")
        selections.update(votes)
    by_edition = {}
    for arm in ARMS:
        counts = Counter()
        details = {}
        for row in sample("maker", public=True):
            q = row["id"]
            slot, fit = selections[q, arm]
            entry = offers[q][arm]
            choice = inspect_selection(
                database[arm],
                row["question"],
                row["genre"],
                tuple(entry["offered"]),
                entry["binding"],
                slot,
                excluded=frozenset(),
            )
            key = choice.key if choice else None
            _, first, second = ratings[q, key] if key else ("", "none", "none")
            supported = first == second == "direct"
            both = fit == "direct" and supported
            addition = key is not None and key not in database["v04"].notes
            flags = dict(
                direct=supported,
                claimed=both,
                unconfirmed=fit == "direct" and not supported,
                first_direct=first == "direct",
                related=first != "none",
                abstain=not key,
                added=addition,
                added_direct=addition and supported,
            )
            counts.update(flags)
            details[q] = dict(slot=slot, fit=fit, key=key, **flags)
        by_edition[arm] = dict(totals=dict(counts), cases=details)

    def flags(arm, k):
        return {q: row[k] for q, row in by_edition[arm]["cases"].items()}

    return dict(
        editions=by_edition,
        identical_keys=sum(flags("v04", "key")[q] == v for q, v in flags("v05", "key").items()),
        effects={
            k: paired(flags("v04", k), flags("v05", k))
            for k in ("direct", "claimed", "related", "unconfirmed")
        },
    )
