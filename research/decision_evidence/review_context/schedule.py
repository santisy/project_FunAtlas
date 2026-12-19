"""Portable passage assignment from the sealed within-game orders. No raw reviews."""

from __future__ import annotations

from collections import Counter, defaultdict

from ..secondary import digest, rank, require

PRIMARY = ("sibling", "wide", "second_core", "random")
ARMS = (*PRIMARY, "lexical", "dense")
ROLES = ("first", *ARMS, "partner")
CODES = frozenset("ARQHN")


def draw(rules):
    chosen = {}
    for k in sorted(rules, key=lambda x: rank("outside-rule", x)):
        row = rules[k]
        which = "reference" if "AA" in row["codes"].values() else "gap"
        chosen.setdefault((which, row["app"]), k)
    return {v: k[0] for k, v in chosen.items()}


def locator(row):
    return digest([row["app"], row["document"], row["span"]])


def rerank(lexical, dense):
    """The integer offset is the index in lexicographic passage-key order."""
    scores = {}
    for lane in (lexical, dense):
        for i, k in enumerate(lane, 1):
            scores[k] = scores.get(k, 0.0) + 1.0 / (60 + i)
    return sorted(scores, key=lambda k: (-scores[k], k))


def panel(rules, pack):
    rows = pack["candidates"]
    keys = [locator(r) for r in rows]
    require(len(rows) == len(set(keys)) and sorted(keys) == keys, "Changed passage order")
    assigned = draw(rules)
    require(
        Counter(assigned.values()) == {"gap": 150, "reference": 72}
        and assigned.keys() == pack["orders"].keys(),
        "Changed title membership",
    )
    origins = {}
    by_name = {}
    pieces = defaultdict(set)
    siblings = defaultdict(set)
    identity = {(p, r["app"]) for r in rules.values() for p in r["codes"]}
    for i, r in enumerate(rows):
        doc = r["app"], r["document"]
        span = r["span"]
        require(
            16 <= r["characters"] <= 545
            and r["characters"] <= span["end"] - span["start"] <= 4 * r["characters"]
            and span["start"] >= 0
            and r["language"] in ("english", "schinese"),
            "Invalid review passage",
        )
        if k := r["anchor"]:
            require(
                doc not in origins and k not in by_name and (k, r["app"]) in identity,
                "Unexpected document",
            )
            origins[doc] = by_name[k] = i
        else:
            pieces[doc[0]].add(i)
            siblings[doc].add(i)
    require(
        set(origins) == set(siblings)
        and len(origins) == 1171
        and sum(len(x) for x in pieces.values()) == 14497,
        "Unpaired passages",
    )
    for doc, index in origins.items():
        origin = rows[index]
        a = origin["span"]
        for i in siblings[doc]:
            b = rows[i]["span"]
            require(
                origin["language"] == rows[i]["language"]
                and (a["end"] <= b["start"] or b["end"] <= a["start"]),
                "Passage overlap",
            )
    result = {}
    original = {}
    for key, group in assigned.items():
        r = rules[key]
        app = r["app"]
        order = pack["orders"][key]
        original[key] = {m: [keys[i] for i in seq] for m, seq in order.items()}
        lex, dense = order["lexical"], order["dense"]
        require(
            set(lex) <= pieces[app] == set(dense)
            and len(lex) == len(set(lex))
            and len(dense) == len(set(dense)),
            "Changed same-title ranks",
        )
        docs = [by_name[p] for p in r["order"]["hybrid"] if p in by_name]
        require(len(docs) == sum(a == app for a, _ in origins), "Missing baselines")
        arms = dict.fromkeys(ROLES)
        count = 0
        if docs:
            wide = rerank(lex, dense)[0]
            pool = siblings[app, rows[docs[0]]["document"]]
            count = len(pool)
            local = rerank([i for i in lex if i in pool], [i for i in dense if i in pool])
            arms.update(
                first=docs[0],
                second_core=docs[1] if len(docs) > 1 else None,
                random=min(pool, key=lambda i: rank("outside-random", [key, keys[i]])),
                sibling=local[0],
                wide=wide,
                dense=dense[0],
                lexical=lex[0] if lex else None,
                partner=origins[app, rows[wide]["document"]],
            )
        chosen = sorted(
            set(arms.values()) - {None}, key=lambda i: rank("outside-shuffle", [key, keys[i]])
        )
        result[key] = dict(
            group=group,
            app=app,
            genre=r["genre"],
            documents=len(docs),
            first_count=count,
            whole_count=len(dense),
            arms=arms,
            cells=chosen,
        )
    require(digest(original) == pack["raw_order"], "Changed ranking")
    return {k: result[k] for k in sorted(result, key=lambda k: rank("outside-board", k))}


def sheet(panels):
    return [(q, row["cells"]) for q, row in panels.items() if row["cells"]]


def labels(panels, codes):
    rows = sheet(panels)
    require(set(codes) == set(range(1, len(rows) + 1)), "Incomplete first reading")
    cells = {}
    for slot, (q, pieces) in enumerate(rows, 1):
        row = codes[slot]
        require(len(row) == len(pieces) and set(row) <= CODES, "Missing grade in row " + str(slot))
        cells.update({(q, i): grade for i, grade in zip(pieces, row, strict=True)})
    return cells


def isolation(first):
    positives = [p for p, k in first.items() if k == "A"]
    controls = [p for p, k in first.items() if k not in ("H", "A")]
    controls.sort(key=lambda p: rank("outside-check", p))
    return sorted(positives + controls[: len(positives)], key=lambda p: rank("outside-isolate", p))


def joint(first, second):
    order = isolation(first)
    require(
        set(second) == set(range(1, len(order) + 1)) and set(second.values()) <= CODES,
        "Incomplete isolated reading",
    )
    return {p: first[p] + second[i] for i, p in enumerate(order, 1)}
