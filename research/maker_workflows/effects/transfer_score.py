"""Bind each vote to an exact paraphrase, even when a source key is shared."""

import json
from collections import Counter

from funatlas.studio.discovery import cite
from research.evidence_loop.holdout import sample
from research.evidence_loop.score import paired

from .edition_score import prior as existing
from .panel import canonical, sha
from .score_search import parse


def identity(pack, key):
    item = cite(pack, key)
    return sha(canonical([key, item.game, item.statement]))


def prepare(packs, windows, ratings, root):
    """Never reuse a judgment when an edition paraphrases the same fragment differently."""
    history = {}
    for (q, k), v in {**existing(root), **ratings}.items():
        p = packs["same" if v[0] == "historical" else "v05"]
        history[q, identity(p, k)] = v
    records = {}
    for arm, ed in windows.items():
        p = packs[arm]
        if p.revision != ed["revision"]:
            raise ValueError("Changed edition")
        for q, group in ed["cases"].items():
            for key in set(group["checked"] + group["standard"]):
                src = cite(p, key)
                if p.sources[p.notes[key].source].channel not in ("review", "discussion"):
                    raise ValueError("Unexpected source")
                records[q, identity(p, key)] = src
    return records, history


def packet(records, history, seed, side):
    unknown = records.keys() - history.keys()
    controls = sorted(
        records.keys() & history.keys(), key=lambda k: sha(canonical([seed, "control", k]))
    )[: len(unknown)]
    todo = unknown | set(controls)

    def mask(*parts):
        return sha(canonical([seed, side, *parts]))[:16]

    rows = []
    lookup = {}
    for row in sample("maker", public=True, evaluation=True):
        q = row["id"]
        items = []
        for t in sorted(k for k in todo if k[0] == q):
            uid = mask(t)
            lookup[uid] = [list(t)]
            r = records[t]
            if r.genre != row["genre"]:
                raise ValueError("Wrong genre")
            items.append(dict(id=uid, game=r.game, statement=r.statement))
        if items:
            rows.append(
                (
                    mask(q),
                    dict(
                        question=row["question"],
                        criterion=row["criterion"],
                        items=sorted(items, key=lambda el: el["id"]),
                    ),
                )
            )
    if len(lookup) != len(todo):
        raise ValueError("Mask collision")
    return b"".join(canonical(r) + b"\n" for _, r in sorted(rows)), lookup


def grade(root, packs, windows, ratings):
    records, history = prepare(packs, windows, ratings, root)
    seed = json.loads((root / "transfer-seed.json").read_bytes())
    tables = []
    for side in "ab":
        raw, lookup = packet(records, history, seed, side)
        sub = root / ("transfer-" + side)
        if raw != (sub / "panel.jsonl").read_bytes():
            raise ValueError("Panel drift")
        tables.append(parse(raw, (sub / "grades.tsv").read_bytes(), lookup))
    a, b = tables
    if a.keys() != b.keys():
        raise ValueError("Incomplete additional ratings")
    votes = {k: history[k] if k in history else ("supplement", a[k], b[k]) for k in sorted(records)}
    controls = a.keys() & history.keys()
    return votes, dict(
        new=len(a) - len(controls),
        controls=len(controls),
        agreement=sum(
            (a[k] == b[k] == "direct") == (history[k][1:] == ("direct", "direct")) for k in controls
        ),
    )


def score(packs, windows, votes):
    old = packs["v04"]
    summaries = {}
    for name, ed in windows.items():
        p = packs[name]
        by_mode = {}
        for mode in ("standard", "checked"):
            counts = Counter()
            cases = {}
            for q, listing in ed["cases"].items():
                keys = listing[mode]
                if len(keys) != len(set(keys)) or len(keys) > (10 if mode == "standard" else 24):
                    raise ValueError("Unexpected comparison")
                labels = {k: votes[q, identity(p, k)] for k in keys}
                added = [k for k in keys if k not in old.notes]
                direct = [k for k, v in labels.items() if v[1:] == ("direct", "direct")]
                row = dict(
                    direct=bool(direct),
                    first=any(v[1] == "direct" for v in labels.values()),
                    useful=any(v[1] != "none" for v in labels.values()),
                    added_direct=bool(set(added) & set(direct)),
                    added=bool(added),
                    n=len(keys),
                    additions=len(added),
                    direct_pairs=len(direct),
                    direct_additions=len(set(added) & set(direct)),
                )
                counts.update(row)
                cases[q] = row
            by_mode[mode] = dict(counts=dict(counts), cases=cases)
        summaries[name] = by_mode
    effects = {}
    for mode in ("standard", "checked"):

        def direct_flags(name, mode=mode):
            return {q: r["direct"] for q, r in summaries[name][mode]["cases"].items()}

        effects[mode] = {
            a: paired(direct_flags("v04"), direct_flags(a)) for a in summaries if a != "v04"
        }
    return dict(editions=summaries, effects=effects)
