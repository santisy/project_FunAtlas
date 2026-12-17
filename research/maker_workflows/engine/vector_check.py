"""Cross-check saved pgvector results with a NumPy scan over every eligible player note."""

from collections import Counter, defaultdict
from math import isclose

import numpy as np

from funatlas.studio import snapshot
from funatlas.studio.examples import scope, subject
from funatlas.studio.indexing import material

from . import exposure, semantic
from .bench import ROOT, read, write
from .grades import fp, require
from .vectors import CachedEncoder

PATH = ROOT / "vector-check.json"


def cases(pack):
    for name, tasks in [("exposure", exposure.population()), ("semantic", semantic.tasks())]:
        raw = read(ROOT / name / ("lists.json" if name == "exposure" else "results.json"))
        require(set(raw) == set(tasks), "Unexpected queries")
        for q, t in tasks.items():
            text = t["question"]
            apps = scope(pack, text, None, None)
            ids = (
                raw[q]["windows"]["semantic"] if name == "exposure" else raw[q]["semantic"]["keys"]
            )
            yield name + "/" + q, subject(pack, text, apps) if apps else text, t["genre"], apps, ids


def unit(values):
    # Round to the values passed to the vector type, then use double precision for the scan.
    a = np.asarray(values, dtype=np.float32).astype(np.float64)
    n = np.linalg.norm(a, axis=-1, keepdims=True)
    require(np.isfinite(a).all() and np.all(n > 0), "Invalid vector")
    return a / n


def scan():
    pack = snapshot.load().pack
    encoder = CachedEncoder()
    groups = defaultdict(list)
    clipped = []
    statement_loss = []
    for row in material(pack):
        if row.key not in pack.notes or pack.sources[row.ref].channel not in {
            "review",
            "discussion",
        }:
            continue
        groups[pack.genres[row.app]].append((row.key, row.text))
        value = encoder.tokenizer.encode("passage: " + row.text)
        if value.overflowing:
            clipped.append(row.key)
            statement = pack.notes[row.key].statement
            end = len("passage: ") + row.text.index(statement) + len(statement)
            if value.overflowing[0].offsets[1][0] < end:
                statement_loss.append(row.key)
    catalog = {}
    for genre, pairs in groups.items():
        keys, docs = zip(*sorted(pairs), strict=True)
        catalog[genre] = (keys, unit(encoder.passages(docs)))
    output = {}
    for label, text, genre, apps, want in cases(pack):
        keys, matrix = catalog[genre]
        scores = matrix @ unit(encoder.query(text))
        valid = [i for i, k in enumerate(keys) if not apps or pack.apps[k] in apps]
        order = sorted(valid, key=lambda i: (-scores[i], keys[i]))
        first = [keys[i] for i in order[:8]]
        given = [keys.index(k) for k in want]
        changes = [
            dict(position=i + 1, gap=abs(float(scores[a] - scores[b])))
            for i, (a, b) in enumerate(zip(given, order[:8], strict=True))
            if a != b
        ]
        output[label] = dict(
            n=len(valid),
            apps=apps,
            genre=genre,
            pgvector=want,
            numpy=first,
            changes=changes,
            margin=float(scores[order[7]] - scores[order[8]]) if len(order) > 8 else None,
        )
    return dict(
        source=pack.revision,
        sizes={name: len(keys) for name, (keys, _) in catalog.items()},
        clipped=sorted(clipped),
        statement_loss=sorted(statement_loss),
        cases=output,
    )


def check(data, pack=None):
    pack = pack or snapshot.load().pack
    counts = Counter()
    worst = 0.0
    expected = Counter(
        pack.genres[pack.apps[k]]
        for k, n in pack.notes.items()
        if pack.sources[n.source].channel in {"review", "discussion"}
    )
    require(data["source"] == pack.revision and data["sizes"] == expected, "Wrong edition")
    sample = {k: (genre, apps, ids) for k, _, genre, apps, ids in cases(pack)}
    require(set(sample) == set(data["cases"]) and len(sample) == 138, "Missing scans")
    for label, c in data["cases"].items():
        a, b = c["pgvector"], c["numpy"]
        require(
            (c["genre"], c["apps"], a) == sample[label] and len(a) == len(b) == 8,
            "Incorrect reference",
        )
        require(len(a) == len(set(a)) and len(b) == len(set(b)), "Duplicate result")
        if not c["apps"]:
            require(c["n"] == expected[c["genre"]], "Wrong scope")
        positions = [i for i, (x, y) in enumerate(zip(a, b, strict=True), 1) if x != y]
        require(positions == [r["position"] for r in c["changes"]], "Bad position trace")
        counts["lists"] += 1
        counts["identical_order"] += int(a == b)
        counts["identical_set"] += int(set(a) == set(b))
        counts["identical_first"] += int(a[0] == b[0])
        counts["matching_positions"] += len(a) - len(positions)
        counts["comparisons"] += c["n"]
        for r in c["changes"]:
            worst = max(worst, r["gap"])
    return dict(
        **counts,
        largest_discrepancy=worst,
        clipped=len(data["clipped"]),
        statement_loss=len(data["statement_loss"]),
        notes=sum(data["sizes"].values()),
        digest=fp(data),
    )


def main():
    data = scan()
    if PATH.exists():
        previous = read(PATH)
        for q, case in data["cases"].items():
            old = previous["cases"][q]
            require(
                case["margin"] == old["margin"]
                or (
                    case["margin"] is not None
                    and old["margin"] is not None
                    and isclose(case["margin"], old["margin"], abs_tol=1e-10)
                ),
                "Margin changed",
            )
            case["margin"] = old["margin"]
        require(data == previous, "Independent scan differs")
    print(check(data))
    if not PATH.exists():
        write(PATH, data)


if __name__ == "__main__":
    main()
