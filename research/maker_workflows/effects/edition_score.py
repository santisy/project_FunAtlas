"""Analyze the released-edition difference with a consistent label per question and note."""

from collections import Counter

from funatlas.studio.discovery import cite
from research.evidence_loop.flow import read_grades
from research.evidence_loop.holdout import REPORT, sample
from research.evidence_loop.meter import read
from research.evidence_loop.relevance import label
from research.evidence_loop.sensitivity import panel as challenge

from .panel import ARMS, canonical, sha
from .replay import NEW, OLD
from .score_search import SEARCH, changes, compare, parse


def window_votes():
    expected, first = challenge()
    second = {
        (r["question"], r["id"]): r["fit"] for r in read_grades(REPORT / "check.tsv", expected)
    }
    source = {}
    for q, arms in read(REPORT / "windows.json").items():
        for row in arms.values():
            for k in row["offered"]:
                item = q, label(q, k)
                if first[item] == "direct" and item not in second:
                    raise ValueError("A direct record lacks its second vote")
                source[q, k] = ("historical", first[item], second.get(item))
    return source


def prior(root=SEARCH):
    values = window_votes()
    previous = []
    for s in "ab":
        d = root / ("read-" + s)
        previous.append(
            parse(
                (d / "panel.jsonl").read_bytes(),
                (d / "grades.tsv").read_bytes(),
                read(root / f"map-{s}.json"),
            )
        )
    a, b = previous
    if a.keys() != b.keys():
        raise ValueError("Unpaired vote")
    for pair in a:
        values.setdefault(pair, ("facet", a[pair], b[pair]))
    return values


def pairs(windows):
    if [(k, v["revision"]) for k, v in windows.items()] != [("v04", OLD), ("v05", NEW)]:
        raise ValueError("Different public edition")
    ids = [r["id"] for r in sample("maker", public=True)]
    found = set()
    for e in ARMS:
        cases = windows[e]["cases"]
        if list(cases) != ids:
            raise ValueError("Missing or misplaced question")
        for q, out in cases.items():
            if set(out) != {"standard", "checked"}:
                raise ValueError("Missing method")
            for mode, ks in out.items():
                if len(ks) != len(set(ks)) or len(ks) > (10 if mode == "standard" else 24):
                    raise ValueError("Unexpected list")
                found.update((q, k) for k in ks)
    return found


def additions(edition, windows, previous, seed, side):
    unseen = pairs(windows) - previous.keys()

    def alias(*parts):
        return sha(canonical([seed, side, *parts]))[:16]

    records, lookup = [], {}
    for row in sample("maker", public=True, evaluation=True):
        q = row["id"]
        items = []
        for k in sorted(k for q1, k in unseen if q1 == q):
            src = cite(edition, k)
            if src.genre != row["genre"] or edition.sources[
                edition.notes[k].source
            ].channel not in ("review", "discussion"):
                raise ValueError("Out-of-scope note")
            mask = alias(q, k)
            lookup[mask] = [[q, k]]
            items.append(dict(id=mask, game=src.game, statement=src.statement))
        if items:
            records.append(
                (
                    alias(q),
                    dict(
                        question=row["question"],
                        criterion=row["criterion"],
                        items=sorted(items, key=lambda t: t["id"]),
                    ),
                )
            )
    if len(lookup) != len(unseen):
        raise ValueError("Duplicate masked key")
    return b"".join(canonical(x) + b"\n" for _, x in sorted(records)), lookup


def score(windows, ratings, parent):
    expected = pairs(windows)
    if ratings.keys() != expected:
        raise ValueError("Incomplete evidence grades")
    primary = {k: t[1] for k, t in ratings.items()}
    agreed = {k: ("direct" if a == b == "direct" else "none") for k, (_, a, b) in ratings.items()}
    groups = {}
    for name, data in windows.items():
        for mode in ("standard", "checked", "ten"):
            groups[name + "_" + mode] = {
                q: (listing["checked"][:10] if mode == "ten" else listing[mode])
                for q, listing in data["cases"].items()
            }
    first = compare(groups, primary)
    both = compare(groups, agreed)
    for arm in both.values():
        del arm["totals"]["related_three"]
        for row in arm["cases"].values():
            del row["related_three"]
    shifts = {}
    contrast = []
    for mode in ("standard", "checked", "ten"):
        old = "v04_" + mode
        new = "v05_" + mode
        contrast.append((old, new))
        a, b = ({(q, k) for q, keys in groups[name].items() for k in keys} for name in (old, new))

        def tally(items):
            return dict(
                pairs=len(items),
                questions=len({q for q, k in items}),
                distinct=len({k for q, k in items}),
                direct=sum(agreed[t] == "direct" for t in items),
                related=sum(primary[t] != "none" for t in items),
            )

        shifts[mode] = dict(
            earlier=tally(a),
            later=tally(b),
            entered=tally(b - a),
            displaced=tally(a - b),
            added=tally({(q, k) for q, k in b if k not in parent.notes}),
            already_in_parent=tally({(q, k) for q, k in b - a if k in parent.notes}),
        )
    return dict(
        first=first,
        joint_direct=both,
        changes=changes(both, contrast, ("direct_any", "direct_three")),
        shifts=shifts,
        readings=dict(Counter(val[0] for val in ratings.values())),
    )


def merged(root, release, windows):
    earlier = prior(root)
    seed = read(root / "edition-seed.json")
    reread = []
    for s in "ab":
        sub = root / ("edition-" + s)
        raw, mp = additions(release, windows, earlier, seed, s)
        if raw != (sub / "panel.jsonl").read_bytes():
            raise ValueError("Mismatched new packet")
        reread.append(parse(raw, (sub / "grades.tsv").read_bytes(), mp))
    a, b = reread
    if a.keys() != b.keys() or earlier.keys() & a.keys():
        raise ValueError("A vote was overwritten or missing")
    return {
        pair: earlier[pair] if pair in earlier else ("new", a[pair], b[pair])
        for pair in sorted(pairs(windows))
    }
